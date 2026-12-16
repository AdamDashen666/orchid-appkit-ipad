import Foundation
import SwiftBuild
import SWBBuildService

@main
enum ServiceTest {
    static func main() async throws {
        #if targetEnvironment(simulator)
        let environment="sim"
        #elseif os(iOS)
        let environment="device"
        #else
        let environment="mac"
        #endif
        print("SWBUILD_SERVICE_BEGIN",environment)
        let service=try await SwiftBuild.SWBBuildService(connectionMode:.inProcessStatic { input,output,plugins,completion in
            swiftbuildServiceEntryPoint(inputFD:input,outputFD:output,pluginsDirectory:plugins,completion:completion)
        })
        try await service.checkAlive()
        print("SWBUILD_SERVICE_PING",environment)
        let before=try await service.listSessions()
        guard before.isEmpty else {fatalError("unexpected initial session")}
        try await service.clearAllCaches()
        let statistics=try await service.getStatisticsDump()
        print("SWBUILD_SERVICE_STATISTICS",environment,statistics.utf8.count)
        try await service.checkAlive()
        await service.close()
        print("SWBUILD_SERVICE_PASS",environment,"in-process",before.count)
    }
}
