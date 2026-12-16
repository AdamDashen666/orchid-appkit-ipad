// Standalone Clang-only control. Same wrapping integer arithmetic as ScoreStandard.swift.
int __attribute__((swiftcall)) orchid_score(int left,int right) {
    int wrapped=(int)((unsigned int)left*(unsigned int)right);
    return wrapped>0?wrapped:0;
}
