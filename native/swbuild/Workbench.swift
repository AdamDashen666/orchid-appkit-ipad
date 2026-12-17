import Foundation
import SwiftBuild
import SWBProjectModel
import SWBBuildService

#if !ORCHID_STUDIO
typealias StudioPlan = Never
#endif

enum WorkbenchError: Error {
    case validation(String)
    case externalTool
}

private struct Serializer: IDEPIFSerializer {
    func objectSignature(_ object: any IDEPIFObject) -> String {
        // The objects below use explicit, per-run signatures.
        return "Orchid-\(pifEncodingSchemaVersion)-\(type(of:object).pifObjectTypeName)"
    }
}

private struct LabTools: SWBPlanningOperationDelegate {
    let base:URL
    let log:Workbench.Log
    let studio:StudioPlan?
    func provisioningTaskInputs(targetGUID: String,
            provisioningSourceData: SWBProvisioningTaskInputsSourceData) async -> SWBProvisioningTaskInputs {
        SWBProvisioningTaskInputs(identitySerialNumber:nil)
    }
    func executeExternalTool(commandLine: [String], workingDirectory: String?,
            environment: [String:String]) async throws -> SWBExternalToolResult {
        #if os(macOS)
        // For this read-only host control, allow only the normal system Clang
        // macro probe on the empty file during tool discovery.
        if let name=commandLine.first,name.hasPrefix("/Applications/Xcode"),
            name.hasSuffix("/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang"),
            Array(commandLine.dropFirst().prefix(3))==["-v","-E","-dM"],
            Array(commandLine.suffix(2))==["-c","/dev/null"] {
            return .deferred
        }
        #endif
        #if ORCHID_CLIENT
        return try ClientPhases.handle(commandLine,env:environment,base:base,log:log)
        #elseif ORCHID_FORGE
        return try await Forge.handle(commandLine,env:environment,base:base,log:log)
        #elseif ORCHID_STUDIO
        guard let plan=studio else {throw WorkbenchError.externalTool}
        return try await plan.handle(commandLine,env:environment,log:log)
        #else
        throw WorkbenchError.externalTool
        #endif
    }
}

enum Workbench {
    static var environment:String {
        #if targetEnvironment(simulator)
        return "sim"
        #elseif os(iOS)
        return "device"
        #else
        return "mac"
        #endif
    }
    private static func require(_ condition:Bool,_ reason:String) throws {
        if !condition {throw WorkbenchError.validation(reason)}
    }

    // One project with two dependencies and an unrelated target. The unrelated
    // target must be returned by workspaceInfo but excluded from the closure.
    static func makePIF(_ base:URL,studio:StudioPlan?=nil) throws -> SWBPropertyListItem {
        #if ORCHID_STUDIO
        guard let plan=studio else {throw WorkbenchError.externalTool}
        let name=plan.product
        #else
        let name="Orchard"
        #endif
        let project=PIF.Project(id:"P1",path:base.appendingPathComponent(name+".xcodeproj").path,
                          projectDir:base.path,name:name,isPackage:false)
        let models=project.addAggregateTarget(id:"T1",name:"Model")
        let views=project.addAggregateTarget(id:"T2",name:"Views")
        let release=project.addAggregateTarget(id:"T3",name:name)
        _=project.addAggregateTarget(id:"T4",name:"Unused")
        views.addDependency(on:models.id,platformFilters:[])
        release.addDependency(on:views.id,platformFilters:[])
        #if ORCHID_CLIENT
        for target in [models,views,release] {try ClientPhases.attach(target,base:base)}
        #elseif ORCHID_FORGE
        for target in [models,views,release] {try Forge.attach(target,base:base)}
        #elseif ORCHID_STUDIO
        for target in [models,views,release] {try plan.attach(target)}
        #endif
        let token=UUID().uuidString
        var settings=PIF.BuildSettings()
        #if os(iOS)
        settings.SDKROOT="orchid1.0"
        settings.SUPPORTED_PLATFORMS=["orchid"]
        #endif
        for config in ["Debug","Release"] {
            project.addBuildConfig(name:config,settings:settings)
            for t in project.targets {t.addBuildConfig(name:config,settings:settings)}
        }
        for t in project.targets {t.signature=token+"-"+t.id}
        let serializer=Serializer()
        let content:PIFDict=["guid":"W1","name":"Expedition","path":base.appendingPathComponent("Expedition.xcworkspace").path,"projects":[token+"-P1"]]
        var records:[PIFDict]=[
            ["type":"workspace","signature":token+"-W1","contents":content],
            ["type":"project","signature":token+"-P1","contents":project.serialize(to:serializer)]]
        for t in project.targets {
            records.append(["type":"target","signature":token+"-"+t.id,"contents":t.serialize(to:serializer)])
        }
        return try SWBPropertyListItem(unsafePropertyList:records)
    }

    typealias Log = @Sendable (String) -> Void
    static func run(source:String?=nil,studio:StudioPlan?=nil,log:@escaping Log) async throws {
        let fm=FileManager.default
        let base=fm.temporaryDirectory.appendingPathComponent("Orchid-"+UUID().uuidString,isDirectory:true)
        let resources=Bundle.main.resourceURL ?? Bundle.main.bundleURL
        let cache=base.appendingPathComponent("Cache")
        let localDeveloper=base.appendingPathComponent("Developer")
        for dir in [base,cache,localDeveloper] {
            try fm.createDirectory(at:dir,withIntermediateDirectories:true)
        }
        defer {try? fm.removeItem(at:base)}
        #if ORCHID_FORGE
        try Forge.setup(base,source:source,log:log)
        #endif
        let pif=try makePIF(base,studio:studio)
        log("SWB_PIF_READY \(environment) \(pifEncodingSchemaVersion) 1 4")
        #if os(macOS)
        let developer=ProcessInfo.processInfo.environment["DEVELOPER_DIR"] ?? localDeveloper.path
        #else
        let developer=localDeveloper.path
        // PIF uses aggregate targets. Any app-owned work uses fixed client phases.
        // Register its own metadata with the documented "default" alias. Do
        // not name this toolchain XcodeDefault or claim an SDK is present.
        let descriptor=localDeveloper.appendingPathComponent("Toolchains/Orchid.xctoolchain",isDirectory:true)
        try fm.createDirectory(at:descriptor,withIntermediateDirectories:true)
        let tool:[String:Any]=["Name":"Orchid Aggregate","Identifier":"org.localtest.orchid.aggregate",
                               "Version":"1.0","Aliases":["default"]]
        try PropertyListSerialization.data(fromPropertyList:tool,format:.xml,options:0)
            .write(to:descriptor.appendingPathComponent("ToolchainInfo.plist"),options:.atomic)
        // These aggregate targets run entirely on the client. The registry
        // still requires a platform and an SDK record, even without sources.
        // These two plists describe Orchid only and contain no Apple SDK data.
        let platform=localDeveloper.appendingPathComponent("Platforms/Orchid.platform",isDirectory:true)
        let sysroot=platform.appendingPathComponent("Developer/SDKs/Orchid.sdk",isDirectory:true)
        try fm.createDirectory(at:sysroot,withIntermediateDirectories:true)
        let manifest:[String:Any]=["Name":"orchid","Type":"Platform","Description":"Orchid Planning",
            "Identifier":"org.localtest.orchid.planning","FamilyName":"Orchid",
            "FamilyIdentifier":"org.localtest.orchid","Version":"1.0","IsDeploymentPlatform":"NO"]
        let sdk:[String:Any]=["CanonicalName":"orchid1.0","DisplayName":"Orchid Aggregate Metadata",
            "Version":"1.0","IsBaseSDK":"YES","DefaultProperties":["PLATFORM_NAME":"orchid"]]
        for (url,info) in [(platform.appendingPathComponent("Info.plist"),manifest),
                           (sysroot.appendingPathComponent("SDKSettings.plist"),sdk)] {
            try PropertyListSerialization.data(fromPropertyList:info,format:.xml,options:0)
                .write(to:url,options:.atomic)
        }
        #endif
        let service=try await SwiftBuild.SWBBuildService(connectionMode:.inProcessStatic { input,output,plugins,completion in
            swiftbuildServiceEntryPoint(inputFD:input,outputFD:output,pluginsDirectory:plugins,completion:completion)
        })
        do {
            try await service.checkAlive()
            let before=try await service.listSessions()
            try require(before.isEmpty,"initial session")
            log("SWB_LIVE \(environment) 0")
            let (result,diagnostics)=await service.createSession(name:"Orchid",developerPath:developer,
                resourceSearchPaths:[resources.path],cachePath:cache.path,inferiorProductsPath:nil,environment:[:])
            for d in diagnostics.prefix(32) {log("SWB_SESSION_DIAGNOSTIC \(d.kind) \(d.message.prefix(250))")}
            let session=try result.get()
            do {
                let active=try await service.listSessions()
                try require(Array(active.values)==["Orchid"],"expected one active session")
                log("SWB_SESSION_OPEN \(environment) \(active.count)")
                #if os(iOS)
                let identifier=try await session.lookupToolchain(at:descriptor.path)?.rawValue
                try require(identifier=="org.localtest.orchid.aggregate","unexpected toolchain")
                log("SWB_TOOLCHAIN \(environment) org.localtest.orchid.aggregate metadata-only")
                #endif
                try await evaluate(session,base:base,pif:pif,studio:studio,log:log)
            } catch {
                try? await session.close()
                throw error
            }
            try await session.close()
            let closed=try await service.listSessions()
            try require(closed.isEmpty,"session still present")
            try await service.checkAlive()
            log("SWB_SESSION_CLOSED \(environment) 0")
        } catch {
            await service.close()
            throw error
        }
        await service.close()
        #if ORCHID_FORGE
        try Forge.publish(base,log:log)
        #endif
        log("SWB_PLAN_PASS \(environment) in-process")
    }

    private static func evaluate(_ session:SWBBuildServiceSession,base:URL,pif:SWBPropertyListItem,
                         studio:StudioPlan?,log:@escaping Log) async throws {
        // The build service creates workspaceContext only after accepting PIF.
        try await session.sendPIF(pif)
        log("SWB_PIF_ACCEPTED \(environment)")
        #if ORCHID_CLIENT || ORCHID_FORGE || ORCHID_STUDIO
        // This option asks Swift Build to consult the delegate. The delegate
        // never returns .deferred on iOS. All unknown requests are rejected.
        let client=true
        #else
        let client=false
        #endif
        try await session.setUserPreferences(enableDebugActivityLogs:false,enableBuildDebugging:false,
            enableBuildSystemCaching:false,activityTextShorteningLevel:0,usePerConfigurationBuildLocations:true,
            allowsExternalToolExecution:client)
        // WorkspaceContext uses CCHROOT if no DerivedData arena was supplied.
        // On iOS its fallback can resolve to a relative, unwritable path.
        let env=["HOME":base.path,"TMPDIR":base.path,"CCHROOT":base.appendingPathComponent("Cache").path]
        try await session.setUserInfo(SWBUserInfo(userName:"orchid",groupName:"orchid",uid:Int(getuid()),
            gid:Int(getgid()),homeDirectory:base.path,processEnvironment:env,buildSystemEnvironment:env))
        let info=try await session.workspaceInfo()
        let names=info.targetInfos.sorted{$0.guid < $1.guid}.map{$0.guid+"="+$0.targetName}
        #if ORCHID_STUDIO
        guard let plan=studio else {throw WorkbenchError.externalTool}
        let name=plan.product
        #else
        let name="Orchard"
        #endif
        try require(names==["T1=Model","T2=Views","T3="+name,"T4=Unused"] &&
            info.targetInfos.allSatisfy{$0.projectName==name},"PIF target mismatch")
        log("SWB_WORKSPACE \(environment) \(names.joined(separator:","))")
        var params=SWBBuildParameters()
        params.action="build"
        params.configurationName="Debug"
        let closure=try await session.computeDependencyClosure(targetGUIDs:["T3"],buildParameters:params,includeImplicitDependencies:false)
        log("SWB_CLOSURE \(environment) \(closure.joined(separator:","))")
        try require(closure.sorted()==["T1","T2","T3"],"incorrect dependency closure")
        let value=try await session.evaluateMacroAsString("TARGET_NAME",level:.target("T3"),buildParameters:params,overrides:nil)
        try require(value==name,"macro evaluation")
        log("SWB_SETTING \(environment) TARGET_NAME=\(value)")
        #if os(iOS)
        let platform=try await session.evaluateMacroAsString("PLATFORM_NAME",level:.target("T3"),buildParameters:params,overrides:nil)
        let sdk=try await session.evaluateMacroAsString("SDK_NAME",level:.target("T3"),buildParameters:params,overrides:nil)
        log("SWB_REGISTRY \(environment) \(platform) \(sdk)")
        try require(platform=="orchid" && sdk=="orchid1.0","unexpected platform")
        #endif
        var request=SWBBuildRequest()
        request.parameters=params
        request.add(target:SWBConfiguredTarget(guid:"T3",parameters:params))
        let tools=LabTools(base:base,log:log,studio:studio)
        var modes=["description","aggregate"]
        #if ORCHID_CLIENT
        modes += ["unchanged","changed","invalid","recover"]
        #endif
        for mode in modes {
            let planOnly=mode=="description"
            #if ORCHID_CLIENT
            try ClientPhases.prepare(mode,at:base)
            log("SWB_CLIENT_BEGIN "+mode)
            #endif
            let op:SWBBuildOperation
            if planOnly {op=try await session.createBuildOperationForBuildDescriptionOnly(request:request,delegate:tools)}
            else {op=try await session.createBuildOperation(request:request,delegate:tools)}
            var described=false,events=0,tasks=0
            for await event in try await op.start() {
                events += 1
                switch event {
                case .reportBuildDescription(let d):
                    described = !d.buildDescriptionID.isEmpty
                    log("SWB_DESCRIPTION \(environment) \(mode) \(d.buildDescriptionID.prefix(32))")
                case .diagnostic(let d):log("SWB_BUILD_DIAGNOSTIC \(d.kind) \(d.message.prefix(250))")
                case .taskStarted(let t):
                    tasks += 1
                    if tasks<=16 {log("SWB_TASK \(t.ruleInfo.prefix(128))")}
                case .buildCompleted(let b):log("SWB_COMPLETED \(mode) \(b.result)")
                default:break
                }
            }
            await op.waitForCompletion()
            log("SWB_OP \(environment) \(mode) \(op.state) events=\(events) tasks=\(tasks)")
            let achieved = mode=="invalid" ? op.state == .failed : op.state == .succeeded
            try require(achieved && events>0 && (!planOnly || described),"build operation "+mode)
            #if ORCHID_CLIENT
            try ClientPhases.check(mode,at:base,log:log)
            #endif
            if mode=="aggregate" {
                let url=base.appendingPathComponent("Cache/ModuleCache.noindex/Session.modulevalidation")
                try require(FileManager.default.fileExists(atPath:url.path),"session cache not in sandbox")
                log("SWB_CACHE \(environment) Cache/ModuleCache.noindex/Session.modulevalidation")
            }
        }
    }
}
