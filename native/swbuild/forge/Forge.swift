import Foundation
import SwiftBuild
import SWBProjectModel
import OrchidDriver
import CryptoKit

/// The fixed internal stages describe the explicit members of Orchard.
/// There is no interpreter for arbitrary scripts, shell arguments or schemes.
enum Forge {
    static var examples:URL {
        Bundle.main.bundleURL.appendingPathComponent("Native/Examples",isDirectory:true)
    }
    static var destinations:[String] {
        #if targetEnvironment(simulator)
        return ["device","sim"]
        #else
        return ["device"]
        #endif
    }
    static func setup(_ root:URL,source:String?,log:Workbench.Log)throws {
        guard OrchidReadProject(examples.path),let text=source,!text.isEmpty,
              text.utf8.count<=65536,!text.contains("\u{0}") else {throw WorkbenchError.validation("invalid project or source")}
        let fm=FileManager.default
        for item in ["Orchard.xcodeproj","Window.m","Excluded.swift"] {
            try fm.copyItem(at:examples.appendingPathComponent(item),to:root.appendingPathComponent(item))
        }
        try text.write(to:root.appendingPathComponent("Score.swift"),atomically:true,encoding:.utf8)
        for dir in destinations {try fm.createDirectory(at:root.appendingPathComponent(dir),withIntermediateDirectories:false)}
        guard OrchidReadProject(root.path) else {throw WorkbenchError.validation("target source membership changed")}
        log("FORGE_MEMBERS Orchard Score.swift Window.m excluded=1")
        log("FORGE_INPUT "+hash(Data(text.utf8)))
    }
    static func hash(_ data:Data)->String {
        SHA256.hash(data:data).map {String(format:"%02x",$0)}.joined()
    }
    static func paths(_ stage:String,base:URL)throws -> ([String],[String]) {
        let input:[String],output:String
        switch stage {
        case "Model":input=["Score.swift"];output="Swift.o"
        case "Views":input=["Window.m"];output="Window.o"
        case "Orchard":input=destinations.flatMap {dir in ["\(dir)/Swift.o","\(dir)/Window.o"]};output="Orchard.ipa"
        default:throw WorkbenchError.externalTool
        }
        return (input.map {base.appendingPathComponent($0).path},destinations.map {base.appendingPathComponent($0+"/"+output).path})
    }
    static func attach(_ target:PIF.BaseTarget,base:URL) throws {
        let (input,output)=try paths(target.name,base:base)
        let id="Orchid"+target.name
        target.buildPhases.append(PIF.ShellScriptBuildPhase(id:id,name:id,shellPath:"/bin/sh",
            scriptContents:"# Orchid fixed stage "+target.name,inputPaths:input,outputPaths:output,
            emitEnvironment:false,alwaysOutOfDate:false,runOnlyForDeploymentPostprocessing:false,originalObjectID:id))
    }
    static func handle(_ command:[String],env:[String:String],base:URL,log:@escaping Workbench.Log) async throws -> SWBExternalToolResult {
        guard command.count==3,command[0]=="/bin/sh",command[1]=="-c",
              let step=["Model","Views","Orchard"].first(where:{command[2].hasSuffix("/Script-Orchid"+$0+".sh")})
        else {log("FORGE_REJECT unknown tool");throw WorkbenchError.externalTool}
        let (inputs,outputs)=try paths(step,base:base)
        for (key,list) in [("SCRIPT_INPUT_FILE",inputs),("SCRIPT_OUTPUT_FILE",outputs)] {
            guard env[key+"_COUNT"]==String(list.count) else {throw WorkbenchError.validation("file count "+key)}
            for (index,name) in list.enumerated() {
                guard env[key+"_"+String(index)]==name else {throw WorkbenchError.validation("unexpected path "+key)}
            }
        }
        let (rc,summary):(Int32,String)=await withCheckedContinuation { c in
            OrchidInvokeStage(base.path,step) {status,context in c.resume(returning:(status,context))}
        }
        for s in summary.components(separatedBy:"\n") where !s.isEmpty {
            if s.hasPrefix("Swift    ") || s.hasPrefix("Clang    ") || s.hasPrefix("LLD    ") || s.hasPrefix("arm64-apple-") {
                log("FORGE_TOOL "+s)
            } else if rc != 0 && (s.contains("error:") || s.contains("unavailable")) {
                log("FORGE_DETAIL "+String(s.prefix(256)))
            }
        }
        log("FORGE_PHASE \(step) status=\(rc)")
        if rc==0 {
            for file in outputs {
                let bytes=try Data(contentsOf:URL(fileURLWithPath:file))
                guard bytes.count>100,bytes.count<32*1048576 else {throw WorkbenchError.validation("empty native product")}
                let leaf=String(file.dropFirst(base.path.count+1))
                log("FORGE_FILE \(leaf) \(bytes.count) "+hash(bytes))
            }
        }
        return .result(status:.exit(rc),stdout:Data(),stderr:rc==0 ? Data():Data("Orchid stage failed\n".utf8))
    }
    static func publish(_ root:URL,log:Workbench.Log)throws {
        let fm=FileManager.default
        let folder=try fm.url(for:.documentDirectory,in:.userDomainMask,appropriateFor:nil,create:true)
        let packages=try destinations.map {try Data(contentsOf:root.appendingPathComponent($0+"/Orchard.ipa"))}
        guard packages.allSatisfy({$0.starts(with:[80,75,3,4])}) else {throw WorkbenchError.validation("missing archive")}
        for i in 1...999 {
            let prefix=String(format:"Orchard-%02d",i)
            let urls=destinations.map {folder.appendingPathComponent(prefix+($0=="device" ? ".ipa":".sim.zip"))}
            if urls.contains(where:{fm.fileExists(atPath:$0.path)}) {continue}
            for index in urls.indices {
                try packages[index].write(to:urls[index],options:.withoutOverwriting)
                log("FORGE_SAVED "+urls[index].lastPathComponent+" "+hash(packages[index]))
            }
            return
        }
        throw WorkbenchError.validation("run limit reached")
    }
}
