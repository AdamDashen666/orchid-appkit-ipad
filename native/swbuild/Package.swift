// swift-tools-version:6.2
import PackageDescription
let core="swift-build"
func fromCore(_ name:String) -> Target.Dependency { .product(name:name,package:core) }
let package=Package(
    name:"OrchidServiceTests",
    platforms:[.macOS(.v15),.iOS(.v18)],
    dependencies:[.package(path:"../swift-build")],
    targets:[
        .executableTarget(name:"ProjectTest",dependencies:[fromCore("SWBProjectModel")],
            path:"Model",swiftSettings:[.swiftLanguageMode(.v5)]),
        .executableTarget(name:"ServiceTest",dependencies:[fromCore("SwiftBuild"),fromCore("SWBBuildService")],
            path:"Service",swiftSettings:[.swiftLanguageMode(.v5)]),
        .executableTarget(name:"PlanTest",dependencies:[fromCore("SwiftBuild"),fromCore("SWBBuildService"),fromCore("SWBProjectModel")],
            path:"Plan",swiftSettings:[.swiftLanguageMode(.v5)]),
        .executableTarget(name:"OrchidBuild",dependencies:[fromCore("SwiftBuild"),fromCore("SWBBuildService"),fromCore("SWBProjectModel")],
            path:"App",swiftSettings:[.swiftLanguageMode(.v5)])
    ])
