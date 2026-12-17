#if ORCHID_STUDIO
import Foundation
import SwiftBuild
import SWBProjectModel
import CryptoKit

/// A graph made only from the editor's validated, in-memory source membership.
/// Project build settings and scripts are never used as launch arguments.
final class StudioPlan:@unchecked Sendable {
    struct Phase {
        let kind:String
        let input:[String]
        let output:[String]
        var id:String { "Studio"+kind }
    }
    let product:String
    let stages:[Phase]
    let perform:(String)->Int32
    private var next=0
    private let mutex=NSLock()

    init(product:String,paths:[String],root:String,perform:@escaping (String)->Int32) throws {
        let base=URL(fileURLWithPath:root,isDirectory:true)
        let fm=FileManager.default
        let scratch=fm.temporaryDirectory.resolvingSymlinksInPath().standardizedFileURL
        guard base.resolvingSymlinksInPath().standardizedFileURL.deletingLastPathComponent().path==scratch.path,
              UUID(uuidString:base.lastPathComponent) != nil,
              product.range(of:"^[A-Za-z][A-Za-z0-9]{0,39}$",options:.regularExpression) != nil,
              paths.count>0,paths.count<=12,Set(paths).count==paths.count
        else {throw WorkbenchError.validation("workspace")}
        let files=try paths.map { name -> URL in
            let url=base.appendingPathComponent(name)
            let parts=name.components(separatedBy:"/")
            guard !parts.contains(where:{$0.isEmpty || $0.hasPrefix(".")}),
                  !name.contains("\\"),!name.contains("\0"),
                  url.resolvingSymlinksInPath().path.hasPrefix(base.resolvingSymlinksInPath().path+"/"),
                  ["swift","m","c"].contains(url.pathExtension),
                  (try url.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey])).isRegularFile==true,
                  !((try url.resourceValues(forKeys:[.isSymbolicLinkKey])).isSymbolicLink ?? true)
            else {throw WorkbenchError.validation("source")}
            return url
        }
        #if targetEnvironment(simulator)
        let destinations=["device","sim"]
        #else
        let destinations=["device"]
        #endif
        func outputs(_ names:[String])->[String] {
            destinations.flatMap { dir in names.map {base.appendingPathComponent(dir+"/"+$0).path} }
        }
        let swift=files.filter{$0.pathExtension=="swift"}.map{$0.path}
        let c=files.filter{$0.pathExtension != "swift"}.map{$0.path}
        let count=swift.isEmpty ? 0:1
        let models=outputs(count==1 ? ["Swift.o"]:[])
        let views=outputs(c.indices.map{"unit-\($0+count).o"})
        var list=[Phase]()
        if !swift.isEmpty {list.append(Phase(kind:"Swift",input:swift,output:models))}
        if !c.isEmpty {list.append(Phase(kind:"Clang",input:c,output:views))}
        list.append(Phase(kind:"Link",input:models+views,output:outputs(["Result.ipa"])))
        self.product=product
        self.stages=list
        self.perform=perform
    }
    func attach(_ target:PIF.BaseTarget)throws {
        let kind:String
        switch target.id {
        case "T1":kind="Swift"
        case "T2":kind="Clang"
        case "T3":kind="Link"
        default:throw WorkbenchError.externalTool
        }
        guard let phase=stages.first(where:{$0.kind==kind}) else {return}
        target.buildPhases.append(PIF.ShellScriptBuildPhase(id:phase.id,name:phase.id,
            shellPath:"/bin/sh",scriptContents:"# Editor internal "+kind,inputPaths:phase.input,outputPaths:phase.output,
            emitEnvironment:false,alwaysOutOfDate:false,runOnlyForDeploymentPostprocessing:false,originalObjectID:phase.id))
    }
    private func checked(_ argv:[String],_ env:[String:String]) throws -> Phase {
        mutex.lock()
        defer {mutex.unlock()}
        guard next<stages.count else {throw WorkbenchError.externalTool}
        let phase=stages[next]
        guard argv.count==3,argv[0]=="/bin/sh",argv[1]=="-c",
              argv[2].hasSuffix("/Script-"+phase.id+".sh")
        else {throw WorkbenchError.externalTool}
        for (key,files) in [("SCRIPT_INPUT_FILE",phase.input),("SCRIPT_OUTPUT_FILE",phase.output)] {
            guard env[key+"_COUNT"]==String(files.count) else {throw WorkbenchError.validation("count")}
            for (index,path) in files.enumerated() {
                guard env[key+"_"+String(index)]==path else {throw WorkbenchError.validation("input or output")}
            }
        }
        next+=1
        return phase
    }
    func handle(_ argv:[String],env:[String:String],log:@escaping Workbench.Log) async throws -> SWBExternalToolResult {
        let phase=try checked(argv,env)
        // Match the large stack used by the original local compiler driver.
        // The callback invokes only the three statically registered operations.
        let code:Int32=await withCheckedContinuation { result in
            let worker=Thread {
                let rc=self.perform(phase.kind)
                result.resume(returning:rc)
            }
            worker.stackSize=32*1024*1024
            worker.start()
        }
        log("STUDIO_PHASE \(phase.kind) \(code) in=\(phase.input.count) out=\(phase.output.count)")
        if code==0 {
            for path in phase.output {
                let bytes=try Data(contentsOf:URL(fileURLWithPath:path))
                guard bytes.count>100,bytes.count<32*1048576 else {throw WorkbenchError.validation("product")}
                let leaf=path.components(separatedBy:"/").suffix(2).joined(separator:"/")
                let digest=SHA256.hash(data:bytes).map{String(format:"%02x",$0)}.joined()
                log("STUDIO_ARTIFACT \(leaf) \(bytes.count) \(digest)")
            }
        }
        return .result(status:.exit(code),stdout:Data(),stderr:code==0 ? Data():Data("Local compiler stage failed".utf8))
    }
    func finished()->Bool {
        mutex.lock()
        defer {mutex.unlock()}
        return next==stages.count
    }
}

private final class StudioTrace:@unchecked Sendable {
    private let lock=NSLock()
    private var rows=[String]()
    func push(_ row:String) {
        let selected=["STUDIO_PHASE ","STUDIO_ARTIFACT ","SWB_CLOSURE ","SWB_OP ",
                      "SWB_PLAN_PASS ","SWB_SESSION_CLOSED ","SWB_REGISTRY "]
        guard selected.contains(where:row.hasPrefix) else {return}
        lock.lock()
        rows.append(row)
        lock.unlock()
    }
    var text:String {
        lock.lock()
        defer {lock.unlock()}
        return rows.joined(separator:"\n")
    }
}

@objc(OrchidPlanService)
public final class OrchidPlanService:NSObject {
    @objc(runProduct:paths:root:perform:completion:)
    public static func run(product:String,paths:[String],root:String,
                 perform:@escaping (String)->Int32,completion:@escaping (Bool,String)->Void) {
        Task {
            let trace=StudioTrace()
            do {
                let plan=try StudioPlan(product:product,paths:paths,root:root,perform:perform)
                try await Workbench.run(studio:plan) { trace.push($0) }
                guard plan.finished() else {throw WorkbenchError.validation("unfinished graph")}
                completion(true,trace.text)
            } catch {
                completion(false,trace.text+"\nSWB_ERROR "+String(String(describing:error).prefix(360)))
            }
        }
    }
}
#endif
