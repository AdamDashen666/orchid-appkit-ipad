@_cdecl("EditorLineCount")
public func countLines(_ source: UnsafePointer<CChar>) -> Int {
    String(cString: source).utf8.reduce(1) { $0 + ($1 == 10 ? 1 : 0) }
}
