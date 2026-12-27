// The Studio store as a file system of the browser's own disk (OPFS).
//
// SQLite needs its database and the rollback journal to be written synchronously. Both live in
// OPFS files opened with a sync access handle; everything else in the folder is small and stays
// in memory. The journal "exists" while its file is not empty, so a write that was cut off (tab
// closed, phone out of memory) is rolled back by SQLite at the next start.

const ENOENT = 44, EEXIST = 20, ENOTDIR = 54, EPERM = 63, ENOTEMPTY = 55, EINVAL = 28;
const DIR = 0o40777, FILE = 0o100666;

export function storeFileSystem(FS, handles) {
  const fail = (code) => { throw new FS.ErrnoError(code); };

  const memoryFile = () => ({
    data: new Uint8Array(0), length: 0,
    size() { return this.length; },
    read(target, at) {
      const count = Math.max(0, Math.min(target.length, this.length - at));
      if (count) target.set(this.data.subarray(at, at + count));
      return count;
    },
    write(source, at) {
      const end = at + source.length;
      if (end > this.data.length) {
        const grown = new Uint8Array(Math.max(end, this.data.length * 2, 1024));
        grown.set(this.data.subarray(0, this.length));
        this.data = grown;
      }
      this.data.set(source, at);
      this.length = Math.max(this.length, end);
      return source.length;
    },
    truncate(size) {
      if (size > this.data.length) { const grown = new Uint8Array(size); grown.set(this.data.subarray(0, this.length)); this.data = grown; }
      if (size < this.length) this.data.fill(0, size, this.length);
      this.length = size;
    },
    flush() {},
  });
  const diskFile = (handle) => ({
    size: () => handle.getSize(),
    read: (target, at) => handle.read(target, { at }),
    write: (source, at) => handle.write(source, { at }),
    truncate: (size) => handle.truncate(size),
    flush: () => handle.flush(),
  });

  const create = (parent, name, mode) => {
    const node = FS.createNode(parent, name, mode, 0);
    node.node_ops = nodeOps;
    node.stream_ops = streamOps;
    node.atime = node.mtime = node.ctime = Date.now();
    if (FS.isDir(mode)) node.children = new Map();
    else node.file = parent === parent.mount.root && handles[name] ? diskFile(handles[name]) : memoryFile();
    if (parent && parent !== node && parent.children) parent.children.set(name, node);
    return node;
  };

  const nodeOps = {
    getattr(node) {
      const size = FS.isDir(node.mode) ? 4096 : node.file.size();
      return {
        dev: 1, ino: node.id, mode: node.mode, nlink: 1, uid: 0, gid: 0, rdev: 0, size,
        atime: new Date(node.atime), mtime: new Date(node.mtime), ctime: new Date(node.ctime),
        blksize: 4096, blocks: Math.ceil(size / 4096),
      };
    },
    setattr(node, attr) {
      if (attr.mode !== undefined && attr.mode !== null) node.mode = attr.mode;
      if (attr.mtime) node.mtime = Number(attr.mtime);
      if (attr.size !== undefined && attr.size !== null) { node.file.truncate(attr.size); node.mtime = Date.now(); }
    },
    lookup(parent, name) { return parent.children.get(name) || fail(ENOENT); },
    mknod(parent, name, mode) {
      if (parent.children.has(name)) fail(EEXIST);
      return create(parent, name, mode);
    },
    rename(node, target, name) {
      const disk = (folder, key) => folder === folder.mount.root && Boolean(handles[key]);
      if (disk(node.parent, node.name) || disk(target, name)) fail(EPERM);
      node.parent.children.delete(node.name);
      target.children.set(name, node);
      node.name = name;
    },
    unlink(parent, name) {
      const node = parent.children.get(name) || fail(ENOENT);
      if (parent === parent.mount.root && handles[name]) { node.file.truncate(0); node.file.flush(); }
      parent.children.delete(name);
    },
    rmdir(parent, name) {
      const node = parent.children.get(name) || fail(ENOENT);
      if (!node.children) fail(ENOTDIR);
      if (node.children.size) fail(ENOTEMPTY);
      parent.children.delete(name);
    },
    readdir(node) { return [".", "..", ...node.children.keys()]; },
  };

  const streamOps = {
    open(stream) { if ((stream.flags & 512) && stream.node.file) stream.node.file.truncate(0); },
    read(stream, buffer, offset, length, position) {
      return stream.node.file.read(buffer.subarray(offset, offset + length), position);
    },
    write(stream, buffer, offset, length, position) {
      stream.node.mtime = Date.now();
      return stream.node.file.write(buffer.subarray(offset, offset + length), position);
    },
    llseek(stream, offset, whence) {
      let position = offset;
      if (whence === 1) position += stream.position;
      else if (whence === 2) position += stream.node.file.size();
      if (position < 0) fail(EINVAL);
      return position;
    },
    fsync(stream) { if (stream.node.file) stream.node.file.flush(); return 0; },
  };

  return {
    mount(mount) {
      const root = FS.createNode(null, "/", DIR, 0);
      root.mount = mount;
      root.node_ops = nodeOps;
      root.stream_ops = streamOps;
      root.children = new Map();
      root.atime = root.mtime = root.ctime = Date.now();
      mount.root = root;
      for (const [name, handle] of Object.entries(handles)) if (handle.getSize() > 0) create(root, name, FILE);
      return root;
    },
  };
}
