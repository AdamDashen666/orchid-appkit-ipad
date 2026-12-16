// Swift calls this function from Water.swift through the Canvas declarations.
int __attribute__((swiftcall)) pulse_percent(int value,int goal) {
    return goal > 0 ? (int)((long long)value * 100 / goal) : 0;
}
