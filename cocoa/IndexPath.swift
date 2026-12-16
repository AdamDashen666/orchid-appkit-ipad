// A narrow public Swift overlay for the three IndexPath operations used here.
// Foundation is sufficient. Do not import UIKit or the desktop AppKit module.
import Foundation
extension IndexPath {
    public init(item: Int, section: Int) {
        self.init(indexes: [section, item])
    }
    public var section: Int { self[0] }
    public var item: Int { self[1] }
}
