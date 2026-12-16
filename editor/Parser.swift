import Foundation
import SwiftSyntax
import SwiftParser
import SwiftParserDiagnostics

@objc(LabSyntax)
public final class LabSyntax: NSObject {
    @objc(check:)
    public static func check(_ source: String) -> String {
        let tree = Parser.parse(source: source)
        let issues = ParseDiagnosticsGenerator.diagnostics(for: tree)
        guard let first = issues.first else { return "语法通过" }
        let location = first.location(converter: SourceLocationConverter(fileName: "Source.swift", tree: tree))
        return "第 \(location.line) 行 · \(first.message)"
    }
}
