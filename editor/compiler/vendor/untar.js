// Minimal ustar reader, sufficient for archives produced by GNU tar (`tar -c`).
// Handles the GNU long-name/long-link ('L'/'K') and pax ('x'/'g') extensions,
// because sysroot paths and the link names inside them routinely exceed the
// 100-byte ustar name field.

const BLOCK = 512;

const decoder = new TextDecoder();

const readString = (bytes, start, length) => {
  let end = start;
  const max = start + length;
  while (end < max && bytes[end] !== 0) end++;
  return decoder.decode(bytes.subarray(start, end));
};

const readNumber = (bytes, start, length) => {
  // GNU base-256 encoding for values that do not fit the octal field.
  if (bytes[start] & 0x80) {
    let value = BigInt(bytes[start] & 0x7f);
    for (let i = start + 1; i < start + length; i++) {
      value = (value << 8n) | BigInt(bytes[i]);
    }
    return Number(value);
  }
  const text = readString(bytes, start, length).trim();
  return text === '' ? 0 : Number.parseInt(text, 8);
};

// pax extended headers are a sequence of "<length> <key>=<value>\n" records.
const parsePax = (data) => {
  const records = {};
  let offset = 0;
  while (offset < data.length) {
    const space = data.indexOf(0x20, offset);
    if (space < 0) break;
    const length = Number.parseInt(decoder.decode(data.subarray(offset, space)), 10);
    if (!Number.isFinite(length) || length <= 0 || offset + length > data.length) break;
    const record = decoder.decode(data.subarray(space + 1, offset + length - 1));
    const equals = record.indexOf('=');
    if (equals > 0) records[record.slice(0, equals)] = record.slice(equals + 1);
    offset += length;
  }
  return records;
};

const trimTrailingSlash = (path) => path.replace(/\/+$/, '');

/**
 * Walk a ustar archive and report each entry to `sink`.
 *
 * @param {Uint8Array | ArrayBuffer} buffer
 * @param {{ addDirectory: (path: string) => void, addFile: (path: string, data: Uint8Array) => void }} sink
 */
export function untar(buffer, sink) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);

  let offset = 0;
  let pendingName = null;
  let pax = {};

  while (offset + BLOCK <= bytes.length) {
    const header = bytes.subarray(offset, offset + BLOCK);
    offset += BLOCK;

    // End of archive is marked by a zero block (GNU writes two).
    if (header.every((byte) => byte === 0)) break;

    const rawName = readString(header, 0, 100);
    const prefix = readString(header, 345, 155);
    const rawSize = readNumber(header, 124, 12);
    const type = header[156];

    const size = pax.size !== undefined ? Number(pax.size) : rawSize;
    const dataStart = offset;
    const dataEnd = dataStart + size;
    offset += Math.ceil(size / BLOCK) * BLOCK;

    const name = pendingName ?? (prefix ? `${prefix}/${rawName}` : rawName);

    switch (type) {
      case 0x4c: // 'L' — GNU long name for the next entry
        pendingName = readString(bytes, dataStart, size);
        continue;
      case 0x4b: // 'K' — GNU long link name for the next entry
        continue;
      case 0x78: // 'x' — pax header for the next entry
      case 0x67: // 'g' — pax global header
        pax = { ...pax, ...parsePax(bytes.subarray(dataStart, dataEnd)) };
        if (pax.path !== undefined) pendingName = pax.path;
        continue;
      default:
        break;
    }

    const finalName = trimTrailingSlash(name);
    pendingName = null;
    pax = {};

    if (finalName === '') continue;

    if (type === 0x35 /* '5' */) {
      sink.addDirectory(finalName);
    } else if (type === 0x30 /* '0' */ || type === 0x00) {
      sink.addFile(finalName, bytes.subarray(dataStart, dataEnd));
    }
    // Anything else ('2' symlink, '1' hard link, char/block devices, …) is skipped.
  }
}
