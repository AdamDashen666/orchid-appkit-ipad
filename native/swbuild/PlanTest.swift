import Foundation

@main
enum PlanTest {
    static func main() async {
        do {
            try await Workbench.run { message in
                FileHandle.standardOutput.write(Data((message+"\n").utf8))
            }
        } catch {
            print("SWB_FAILURE",Workbench.environment,error)
            exit(1)
        }
    }
}
