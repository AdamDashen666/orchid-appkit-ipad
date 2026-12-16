#if ORCHID_CLIENT
import Foundation
import SwiftBuild
import SWBProjectModel

// Swift Build describes these three phases in the PIF. Each shell phase
// contains only a comment. We never evaluate text or start a shell. An
// authorized request from the built-in graph runs a fixed function here.
enum ClientPhases {
    struct Step {
        let name:String, source:String, product:String
        var id:String { "Orchid"+name }
        var token:String { "# Orchid internal "+name }
    }
    static let steps = [
        Step(name:"Model",source:"number.txt",product:"value.txt"),
        Step(name:"Views",source:"value.txt",product:"display.txt"),
        Step(name:"Orchard",source:"display.txt",product:"result.txt")
    ]
    static func attach(_ target:PIF.BaseTarget,base:URL) throws {
        guard let phase=steps.first(where:{$0.name==target.name}) else {throw WorkbenchError.externalTool}
        let task=PIF.ShellScriptBuildPhase(id:phase.id,name:phase.id,
            shellPath:"/bin/sh",scriptContents:phase.token,
            inputPaths:[base.appendingPathComponent(phase.source).path],
            outputPaths:[base.appendingPathComponent(phase.product).path],emitEnvironment:false,
            alwaysOutOfDate:false,runOnlyForDeploymentPostprocessing:false,originalObjectID:phase.id)
        target.buildPhases.append(task)
    }
    static func handle(_ command:[String],env:[String:String],base:URL,log:Workbench.Log) throws -> SWBExternalToolResult {
        guard command.count==3,command[0]=="/bin/sh",command[1]=="-c",
              let step=steps.first(where:{command[2].hasSuffix("/Script-"+$0.id+".sh")}),
              env["SCRIPT_INPUT_FILE_COUNT"]=="1",env["SCRIPT_OUTPUT_FILE_COUNT"]=="1",
              env["SCRIPT_INPUT_FILE_0"]==base.appendingPathComponent(step.source).path,
              env["SCRIPT_OUTPUT_FILE_0"]==base.appendingPathComponent(step.product).path
        else {
            log("SWB_REJECTED request argc=\(command.count) input=\(env["SCRIPT_INPUT_FILE_COUNT"] ?? "-") output=\(env["SCRIPT_OUTPUT_FILE_COUNT"] ?? "-")")
            throw WorkbenchError.externalTool
        }
        let input=try String(contentsOf:base.appendingPathComponent(step.source),encoding:.utf8)
        guard let value=Int(input),value>=0 && value<1000 else {
            log("SWB_CLIENT_ERROR \(step.name) bad-input")
            return .result(status:.exit(2),stdout:Data(),stderr:Data("invalid number\n".utf8))
        }
        let result:Int
        switch step.name {
        case "Model":result=value*7
        case "Views":result=value+12
        case "Orchard":result=value+3
        default:throw WorkbenchError.externalTool
        }
        try String(result).write(to:base.appendingPathComponent(step.product),atomically:true,encoding:.utf8)
        log("SWB_CLIENT_TASK \(step.name) \(value) \(result)")
        return .result(status:.exit(0),stdout:Data("Orchid client \(result)\n".utf8),stderr:Data())
    }
    static func prepare(_ mode:String,at base:URL)throws {
        let value=["description":"6","changed":"8","invalid":"x","recover":"11"][mode]
        if let value {try value.write(to:base.appendingPathComponent("number.txt"),atomically:true,encoding:.utf8)}
    }
    static func check(_ mode:String,at base:URL,log:Workbench.Log)throws {
        if mode=="description" {
            guard !FileManager.default.fileExists(atPath:base.appendingPathComponent("result.txt").path)
            else {throw WorkbenchError.validation("ran while planning")}
            return
        }
        if mode=="invalid" {log("SWB_EXPECTED_REJECTION bad-input");return}
        let expected=["aggregate":"57","unchanged":"57","changed":"71","recover":"92"][mode]
        let value=try String(contentsOf:base.appendingPathComponent("result.txt"),encoding:.utf8)
        guard value==expected else {throw WorkbenchError.validation("unexpected task result")}
        log("SWB_CLIENT_RESULT \(mode) \(value)")
    }
}
#endif
