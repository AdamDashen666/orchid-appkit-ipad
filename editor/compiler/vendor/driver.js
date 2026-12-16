// The pipeline a browser has to replay, because WASI cannot fork/exec and so there is
// no `swiftc` driver: the embedder invokes the frontend once per source file, then the
// linker, over one filesystem, then runs the result.
//
// The argument vectors mirror `swiftc -target wasm32-unknown-wasip1 -v`, with two
// driver steps deliberately skipped:
//   - `swift-autolink-extract` — the wasm dependency list is the fixed set below;
//   - `-plugin-path` / `-in-process-plugin-server-path` — macros cannot work under WASI.
//
// Deliberately free of runtime imports so both the worker and Node can use it.

export const TARGET = 'wasm32-unknown-wasip1';

export const SYSROOT = '/sysroot';
export const BUILD_DIR = '/build';
export const OBJECTS_DIR = '/build/objects';
export const MODULE_CACHE_DIR = '/build/module-cache';
export const PROGRAM_PATH = '/build/program.wasm';

const SWIFT_STATIC = `${SYSROOT}/swift/lib/swift_static`;
const WASI_SYSROOT = `${SYSROOT}/wasi-sysroot`;
const WASI_LIB = `${WASI_SYSROOT}/lib/wasm32-wasip1`;
const CRTBEGIN = `${WASI_LIB}/crt1-command.o`;
const SWIFTRT = `${SWIFT_STATIC}/wasi/wasm32/swiftrt.o`;
const COMPILER_RT = `${SWIFT_STATIC}/clang/lib/wasip1/libclang_rt.builtins-wasm32.a`;

const SWIFT_LIBS = [
  '-lswiftSwiftOnoneSupport',
  '-lswiftCore',
  '-lswift_Concurrency',
  '-lswift_StringProcessing',
  '-lswift_RegexParser',
  '-ldl',
  '-lc++',
  '-lc++abi',
  '-lm',
  '-lwasi-emulated-mman',
  '-lwasi-emulated-signal',
  '-lwasi-emulated-process-clocks',
];

/** Where a user-supplied filename lands in the virtual filesystem. */
export const sourcePath = (filename) =>
  `${BUILD_DIR}/${String(filename).replace(/^\/+/, '')}`;

/** One object per compiled source, kept out of the way of user filenames. */
export const objectPath = (index) => `${OBJECTS_DIR}/${index}.o`;

/**
 * Compile one source as the primary of a batch, with the module's other sources alongside
 * it. Every source is listed exactly once: the primary as the argument to `-primary-file`,
 * the rest positionally. Repeating the primary as a positional input is a duplicate-input
 * error, which is why the single-file case passes no positional sources at all.
 */
export function frontendArgs({ primary, others = [], object }) {
  return [
    'swift-frontend',
    '-frontend',
    '-c',
    '-primary-file',
    primary,
    ...others,
    '-target',
    TARGET,
    '-disable-objc-interop',
    '-sdk',
    WASI_SYSROOT,
    '-resource-dir',
    SWIFT_STATIC,
    '-use-static-resource-dir',
    '-module-cache-path',
    MODULE_CACHE_DIR,
    '-no-color-diagnostics',
    '-empty-abi-descriptor',
    '-module-name',
    'main',
    '-o',
    object,
  ];
}

/** Link the compiled object(s) into a runnable wasm program. */
export function linkerArgs({ objects, output = PROGRAM_PATH }) {
  return [
    'wasm-ld',
    '-m',
    'wasm32',
    `-L${SWIFT_STATIC}/wasi`,
    `-L${WASI_LIB}`,
    CRTBEGIN,
    SWIFTRT,
    ...objects,
    ...SWIFT_LIBS,
    '--error-limit=0',
    '--threads=1',
    '--global-base=4096',
    '--table-base=4096',
    '-z',
    'stack-size=131072',
    '-lc',
    COMPILER_RT,
    '-o',
    output,
  ];
}

const DIAGNOSTIC_PATTERN = /^(.+?):(\d+):(\d+): (error|warning|note|remark): (.*)$/;

/**
 * Parse `-no-color-diagnostics` output into structured diagnostics. Paths are reported
 * relative to the build directory, so consumers see the filename they supplied rather than
 * an internal `/build/...` path.
 *
 * @returns {{ file: string, line: number, column: number, severity: string, message: string }[]}
 */
export function parseDiagnostics(text) {
  const diagnostics = [];
  for (const line of String(text).split('\n')) {
    const match = DIAGNOSTIC_PATTERN.exec(line.trim());
    if (match === null) continue;
    diagnostics.push({
      file: match[1].replace(`${BUILD_DIR}/`, ''),
      line: Number(match[2]),
      column: Number(match[3]),
      severity: match[4],
      message: match[5],
    });
  }
  return diagnostics;
}
