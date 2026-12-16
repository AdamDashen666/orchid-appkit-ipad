// A small Swift interface to the UIKit controls implemented by Controls.m.
// The C functions use the Swift calling convention. Strings are copied immediately.
enum Slot: Int32 {
    case tag, title, amount, caption, detail, add, remove, reset
}

@_silgen_name("pulse_text")
private func display(_ slot: Int32, _ text: UnsafePointer<CChar>)
@_silgen_name("pulse_progress")
func fill(_ fraction: Double)
@_silgen_name("pulse_accent")
func tint(_ rgb: UInt32)
@_silgen_name("pulse_percent")
func progress(_ current: Int32, _ target: Int32) -> Int32

func set(_ slot: Slot, _ value: String) {
    value.withCString { display(slot.rawValue, $0) }
}
