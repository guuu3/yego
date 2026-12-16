/*
 * 端末内の保存（IndexedDB）。現場は圏外があり得るので、入力は端末内で完結させる（design v1 §7）。
 * 同期先（サーバー）はまだ無い。画面には「端末内のみ」と正直に出す。
 * IndexedDB が使えない環境（プライベートモード等）では、メモリに置いて「保存されない」ことを画面に出す。
 *
 * 物件の形:
 * { id, name, address, created, updated, status: "入力中"|"完了",
 *   sheets: [{ key, form_id, version, series }],
 *   values: { [sheetKey]: { [fieldId]: { v, state } } },   state: 引き継ぎ｜確認済み｜入力済み｜変更済み
 *   history: [{ t, sheet, field, from, to, fromState, toState }] }
 */
(function (root) {
  "use strict";
  const DB = "yego", STORE = "properties", VER = 1;
  let db = null, memory = null, ready = null;

  /** 一度だけ開く。各操作は開き終わるのを待ってから行う（開く前に呼ばれても落ちない） */
  function open() {
    if (ready) return ready;
    ready = new Promise((resolve) => {
      try {
        const req = indexedDB.open(DB, VER);
        req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "id" });
        req.onsuccess = () => { db = req.result; resolve(true); };
        req.onerror = () => { memory = new Map(); resolve(false); };
      } catch (e) {
        memory = new Map();
        resolve(false);
      }
    });
    return ready;
  }

  function tx(mode, fn) {
    return new Promise((resolve, reject) => {
      const t = db.transaction(STORE, mode);
      const st = t.objectStore(STORE);
      const req = fn(st);
      t.oncomplete = () => resolve(req && req.result);
      t.onerror = () => reject(t.error);
    });
  }

  const api = {
    open,
    persistent: () => !!db,
    async all() {
      await open();
      if (memory) return [...memory.values()];
      return tx("readonly", (st) => st.getAll());
    },
    async get(id) {
      await open();
      if (memory) return memory.get(id) || null;
      return (await tx("readonly", (st) => st.get(id))) || null;
    },
    async put(p) {
      await open();
      p.updated = new Date().toISOString();
      const copy = JSON.parse(JSON.stringify(p));
      if (memory) { memory.set(p.id, copy); return; }
      await tx("readwrite", (st) => st.put(copy));
    },
    async remove(id) {
      await open();
      if (memory) { memory.delete(id); return; }
      await tx("readwrite", (st) => st.delete(id));
    },
    newId() {
      return "p" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
    },
  };
  root.YegoStore = api;
})(globalThis);
