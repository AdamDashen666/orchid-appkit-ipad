// Pulse · 本机 iPad 工程
// 试着改一杯的容量，保存后重新打包。
let milliliters = 250
let target = 8

@_cdecl("pulse_render")
public func render(_ cups: Int32) {
    let count = Int(cups)
    let volume = count * milliliters
    let percent = progress(cups, Int32(target))
    let messages = ["今天的第一杯", "记得休息一下", "已经过半", "今天的目标完成了"]
    let stage = count == 0 ? 0 : count < target / 2 ? 1 : count < target ? 2 : 3

    set(.tag, "PULSE     /     WATER")
    set(.title, "饮水记录")
    set(.amount, "\(volume) mL")
    set(.caption, "\(count) 杯    /    \(messages[stage])")
    set(.detail, "目标 \(target * milliliters) mL     ·     \(percent)%")
    set(.add, "+ 一杯")
    set(.remove, "− 一杯")
    set(.reset, "清零")
    tint(0x2C61BA)
    fill(Double(min(100, percent)) / 100)
}
