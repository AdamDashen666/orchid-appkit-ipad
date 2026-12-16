// A pure Swift function. The Objective-C entry point supplies the two inputs.
func product<T: FixedWidthInteger>(_ x: T, _ y: T) -> T {
    x &* y
}

@_silgen_name("orchid_score")
public func score(_ left: Int32, _ right: Int32) -> Int32 {
    let distance = product(left, right)
    return max(0, distance)
}
