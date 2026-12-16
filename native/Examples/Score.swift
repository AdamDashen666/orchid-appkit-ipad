// The first SDK-free experiment uses Swift's builtin integer type.
@_silgen_name("orchid_score")
public func score(_ left: Builtin.Int32, _ right: Builtin.Int32) -> Builtin.Int32 {
    Builtin.mul_Int32(left, right)
}
