import path from 'node:path';
import { fileURLToPath } from 'node:url';
import Fastify from 'fastify';
import fastifyStatic from '@fastify/static';
import { config } from '../config.js';
import { ollamaStatus } from '../agent/ollama.js';
import type { AgentRunner } from '../agent/agent.js';
import type { Memory } from '../agent/memory.js';
import type { WorkflowEngine } from '../workflows/engine.js';

const publicDir = path.join(path.dirname(fileURLToPath(import.meta.url)), 'public');

export async function startServer(deps: { agent: AgentRunner; memory: Memory; engine: WorkflowEngine }) {
  const app = Fastify({ logger: false });

  await app.register(fastifyStatic, { root: publicDir, prefix: '/' });

  app.get('/api/health', async () => {
    const status = await ollamaStatus();
    return { ok: status.ok, error: status.error ?? null, model: config.model, models: status.models };
  });

  app.post('/api/chat', async (request, reply) => {
    const body = request.body as { message?: string; session?: string } | undefined;
    if (!body?.message?.trim()) {
      return reply.code(400).send({ error: 'message is required' });
    }

    const session = body.session?.trim() || 'dashboard';

    try {
      const answer = await deps.agent(session, body.message.trim());
      return { reply: answer, session };
    } catch (error) {
      return reply.code(502).send({ error: error instanceof Error ? error.message : String(error) });
    }
  });

  app.get('/api/sessions/:session/messages', async (request) => {
    const { session } = request.params as { session: string };
    return { messages: deps.memory.getHistory(session, 100) };
  });

  app.delete('/api/sessions/:session', async (request) => {
    const { session } = request.params as { session: string };
    deps.memory.clearSession(session);
    return { ok: true };
  });

  app.get('/api/workflows', async () => ({ workflows: deps.engine.list() }));

  app.post('/api/workflows/reload', async () => {
    deps.engine.load();
    deps.engine.startSchedules();
    return { workflows: deps.engine.list() };
  });

  app.post('/api/workflows/:name/run', async (request, reply) => {
    const { name } = request.params as { name: string };
    try {
      const output = await deps.engine.run(name, 'dashboard');
      return { ok: true, output };
    } catch (error) {
      return reply.code(400).send({ error: error instanceof Error ? error.message : String(error) });
    }
  });

  app.get('/api/runs', async (request) => {
    const { limit } = request.query as { limit?: string };
    const parsed = Number(limit ?? 20);
    return { runs: deps.memory.listRuns(Number.isFinite(parsed) ? Math.min(Math.max(parsed, 1), 100) : 20) };
  });

  await app.listen({ port: config.port, host: '127.0.0.1' });
  console.log(`[server] dashboard at http://localhost:${config.port}`);
  return app;
}
