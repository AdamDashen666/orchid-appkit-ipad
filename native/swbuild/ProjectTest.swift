import Foundation
import SWBProjectModel

@main
enum ProjectTest {
    static func main() throws {
        #if targetEnvironment(simulator)
        let environment="sim"
        #elseif os(iOS)
        let environment="device"
        #else
        let environment="mac"
        #endif
        let base=FileManager.default.temporaryDirectory.appendingPathComponent("Orchid")
        let p=PIF.Project(id:"P1",path:base.appendingPathComponent("Orchard.xcodeproj").path,
                          projectDir:base.path,name:"Orchard",isPackage:false)
        p.addBuildConfig(name:"Debug")
        p.addBuildConfig(name:"Release")
        let t=try p.addTargetThrowing(id:"T1", productType:.application, name:"Orchard", productName:"Orchard",approvedByUser:true)
        let g=p.mainGroup.addGroup(path:"Sources")
        let inputs=["Score.swift","Window.m"]
        for path in inputs {
            let ref=g.addFileReference(path:path,fileType:path.hasSuffix(".swift") ? "sourcecode.swift" : "sourcecode.c.objc")
            t.addSourceFile(ref:ref)
        }
        var rejected=false
        do {
            try p.addTargetThrowing(id:"T1",productType:.application,name:"Duplicate",productName:"Duplicate",approvedByUser:true)
        } catch {rejected=true}
        guard p.targets.count==1, p.buildConfigs.count==2, t.buildPhases.count==1, g.subitems.count==2,
              pifEncodingSchemaVersion>0,rejected else {fatalError("bad project model")}
        print("SWBUILD_MODEL_PASS",environment,pifEncodingSchemaVersion,p.name,p.targets.count,p.buildConfigs.count,
              inputs.joined(separator:","),"duplicate-rejected")
    }
}
