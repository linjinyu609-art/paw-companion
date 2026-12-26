// 每次读写均处理完整快照。并发入座或重复提交时只允许一个版本写入成功。
export function memoryStore() {
  const rooms = new Map();
  return {
    purge(now) {
      for (const [code, doc] of rooms) if (doc.expiresAt <= now) rooms.delete(code);
    },
    read(code) { return rooms.get(code); },
    insert(code, doc) {
      if (rooms.has(code)) return false;
      rooms.set(code, doc);
      return true;
    },
    replace(code, version, doc) {
      if (rooms.get(code)?.version !== version) return false;
      rooms.set(code, doc);
      return true;
    }
  };
}

// Node SDK 与微信 SDK 的写入参数和结果结构不同，两个客户端使用不同集合。
export function webStore(db, name = "paw_hongshi_web") {
  const rooms = db.collection(name);
  return {
    purge: now => rooms.where({ expiresAt: db.command.lte(now) }).remove(),
    async read(code) {
      return (await rooms.where({ _id: code }).get()).data[0];
    },
    async insert(code, doc) {
      try {
        await rooms.add({ _id: code, ...doc });
        return true;
      } catch (err) {
        if (await this.read(code)) return false;
        throw err;
      }
    },
    async replace(code, version, doc) {
      const result = await rooms.where({ _id: code, version }).update(doc);
      return result.updated === 1;
    }
  };
}
