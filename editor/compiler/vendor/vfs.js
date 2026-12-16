// Builds a `@bjorn3/browser_wasi_shim` in-memory directory tree that the compiler
// tools and the compiled program all share.

import { Directory, Fd, File, wasi as wasiDefs } from '@bjorn3/browser_wasi_shim';
import { untar } from './untar.js';

const toUint8 = (data) => (data instanceof Uint8Array ? data : new Uint8Array(data));

export const splitPath = (path) =>
  String(path)
    .split('/')
    .filter((part) => part !== '' && part !== '.');

/** @returns {Directory} an empty root directory */
export function createRoot() {
  return new Directory(new Map());
}

/**
 * Create (if needed) and return the directory at `path`.
 * @returns {Directory}
 */
export function ensureDirectory(root, path) {
  let dir = root;
  for (const part of splitPath(path)) {
    let entry = dir.contents.get(part);
    if (entry === undefined) {
      entry = new Directory(new Map());
      dir.contents.set(part, entry);
    }
    if (!(entry instanceof Directory)) {
      throw new Error(`cannot create directory "${path}": "${part}" already exists as a file`);
    }
    dir = entry;
  }
  return dir;
}

/**
 * Replace the directory at `path` with a fresh empty one, discarding its contents.
 * Used to give each compile a clean build tree: a stale Clang module cache makes the
 * next run fail, because WASI has no thread/lock support and the leftover temp entries
 * trip `path_unlink_file` over a directory (EISDIR).
 */
export function resetDirectory(root, path) {
  const parts = splitPath(path);
  const name = parts.pop();
  if (name === undefined) throw new Error('resetDirectory: empty path');
  const dir = new Directory(new Map());
  ensureDirectory(root, parts.join('/')).contents.set(name, dir);
  return dir;
}

/** Write a file at `path`, creating parent directories as needed. */
export function addFile(root, path, data) {
  const parts = splitPath(path);
  const name = parts.pop();
  if (name === undefined) throw new Error('addFile: empty path');
  ensureDirectory(root, parts.join('/')).contents.set(name, new File(toUint8(data)));
}

/**
 * Extract a tar archive into the tree, rooted at `mountPoint`.
 * Archive entry names are preserved, so a tar containing `wasi-sysroot/…` and
 * `swift/…` mounted at `/sysroot` lands at `/sysroot/wasi-sysroot/…` and
 * `/sysroot/swift/…` — exactly the layout the toolchain's argv expects.
 */
export function mountTar(root, tarBytes, mountPoint = '') {
  const base = splitPath(mountPoint);
  const resolve = (path) => [...base, ...splitPath(path)].join('/');
  untar(tarBytes, {
    addDirectory: (path) => ensureDirectory(root, resolve(path)),
    addFile: (path, data) => addFile(root, resolve(path), data),
  });
}

/** Reads a file back out of the tree as a Uint8Array. */
export function readFile(root, path) {
  const parts = splitPath(path);
  const name = parts.pop();
  const parent = parts.reduce((dir, part) => {
    const entry = dir.contents.get(part);
    return entry instanceof Directory ? entry : undefined;
  }, root);
  const entry = parent?.contents.get(name);
  if (!(entry instanceof File)) throw new Error(`readFile: "${path}" is not a file`);
  return entry.data;
}

/** fd 0 — a finite stdin backed by a string, as the WASI shim does not ship one. */
export class StdinFd extends Fd {
  #data;
  #offset = 0;

  constructor(text = '') {
    super();
    this.#data = new TextEncoder().encode(text);
  }

  fd_read(size) {
    const end = Math.min(this.#offset + size, this.#data.length);
    const data = this.#data.subarray(this.#offset, end);
    this.#offset = end;
    return { ret: 0, data };
  }

  fd_fdstat_get() {
    return { ret: 0, fdstat: new wasiDefs.Fdstat(wasiDefs.FILETYPE_CHARACTER_DEVICE, 0) };
  }
}
