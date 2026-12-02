import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';

export type StoredMessage = {
  role: 'user' | 'assistant';
  content: string;
  createdAt: string;
};

export type WorkflowRun = {
  id: number;
  workflow: string;
  trigger: string;
  status: 'success' | 'error';
  output: string;
  startedAt: string;
  finishedAt: string;
};

export type Note = {
  id: number;
  content: string;
  createdAt: string;
};

export class Memory {
  private db: DatabaseSync;

  constructor(dataDir: string) {
    fs.mkdirSync(dataDir, { recursive: true });
    this.db = new DatabaseSync(path.join(dataDir, 'dexter.db'));
    this.db.exec(`
      PRAGMA journal_mode = WAL;

      CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
      );
      CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session, id);

      CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
      );

      CREATE TABLE IF NOT EXISTS workflow_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workflow TEXT NOT NULL,
        trigger TEXT NOT NULL,
        status TEXT NOT NULL,
        output TEXT NOT NULL,
        started_at TEXT NOT NULL,
        finished_at TEXT NOT NULL
      );
    `);
  }

  addMessage(session: string, role: 'user' | 'assistant', content: string): void {
    this.db.prepare('INSERT INTO messages (session, role, content) VALUES (?, ?, ?)').run(session, role, content);
  }

  getHistory(session: string, limit = 20): StoredMessage[] {
    const rows = this.db
      .prepare('SELECT role, content, created_at FROM messages WHERE session = ? ORDER BY id DESC LIMIT ?')
      .all(session, limit) as Array<{ role: string; content: string; created_at: string }>;

    return rows.reverse().map((row) => ({
      role: row.role as StoredMessage['role'],
      content: row.content,
      createdAt: row.created_at,
    }));
  }

  clearSession(session: string): void {
    this.db.prepare('DELETE FROM messages WHERE session = ?').run(session);
  }

  saveNote(content: string): number {
    const result = this.db.prepare('INSERT INTO notes (content) VALUES (?)').run(content);
    return Number(result.lastInsertRowid);
  }

  listNotes(limit = 20): Note[] {
    const rows = this.db
      .prepare('SELECT id, content, created_at FROM notes ORDER BY id DESC LIMIT ?')
      .all(limit) as Array<{ id: number; content: string; created_at: string }>;

    return rows.map((row) => ({ id: row.id, content: row.content, createdAt: row.created_at }));
  }

  logRun(run: Omit<WorkflowRun, 'id'>): number {
    const result = this.db
      .prepare(
        'INSERT INTO workflow_runs (workflow, trigger, status, output, started_at, finished_at) VALUES (?, ?, ?, ?, ?, ?)',
      )
      .run(run.workflow, run.trigger, run.status, run.output, run.startedAt, run.finishedAt);
    return Number(result.lastInsertRowid);
  }

  listRuns(limit = 20): WorkflowRun[] {
    const rows = this.db
      .prepare('SELECT * FROM workflow_runs ORDER BY id DESC LIMIT ?')
      .all(limit) as Array<{
      id: number;
      workflow: string;
      trigger: string;
      status: 'success' | 'error';
      output: string;
      started_at: string;
      finished_at: string;
    }>;

    return rows.map((row) => ({
      id: row.id,
      workflow: row.workflow,
      trigger: row.trigger,
      status: row.status,
      output: row.output,
      startedAt: row.started_at,
      finishedAt: row.finished_at,
    }));
  }

  close(): void {
    this.db.close();
  }
}
