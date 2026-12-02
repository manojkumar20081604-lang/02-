import fs from 'node:fs';
import { config } from './config.js';
import { Memory } from './agent/memory.js';
import { ToolRegistry, noteTools, timeTool, webFetchTool } from './agent/tools.js';
import { createAgent } from './agent/agent.js';
import { WorkflowEngine } from './workflows/engine.js';
import { startTelegram } from './channels/telegram.js';
import { startCli } from './channels/cli.js';
import { startServer } from './server/app.js';

async function main(): Promise<void> {
  fs.mkdirSync(config.dataDir, { recursive: true });
  fs.mkdirSync(config.workflowsDir, { recursive: true });

  const memory = new Memory(config.dataDir);
  const registry = new ToolRegistry();

  registry.register(timeTool());
  for (const tool of noteTools(memory)) {
    registry.register(tool);
  }
  registry.register(webFetchTool());

  const agent = createAgent(memory, registry);

  const notifications: { send?: (text: string) => Promise<void> } = {};
  const engine = new WorkflowEngine({
    workflowsDir: config.workflowsDir,
    memory,
    runAgent: agent,
    notify: async (text) => {
      if (!notifications.send) {
        throw new Error('Telegram is not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.');
      }
      await notifications.send(text);
    },
  });

  registry.register({
    definition: {
      type: 'function',
      function: {
        name: 'list_workflows',
        description: 'List the available automation workflows with their schedules.',
        parameters: { type: 'object', properties: {} },
      },
    },
    execute: async () => JSON.stringify(engine.list(), null, 2),
  });

  registry.register({
    definition: {
      type: 'function',
      function: {
        name: 'run_workflow',
        description: 'Run an automation workflow by name and return its output.',
        parameters: {
          type: 'object',
          properties: {
            name: { type: 'string', description: 'The workflow name, for example daily-briefing.' },
          },
          required: ['name'],
        },
      },
    },
    execute: async (args) => engine.run(String(args.name ?? '')),
  });

  engine.load();
  engine.startSchedules();

  let bot: ReturnType<typeof startTelegram> | undefined;
  if (config.telegramToken) {
    bot = startTelegram(config.telegramToken, agent);
    if (config.telegramChatId) {
      notifications.send = async (text) => {
        await bot!.api.sendMessage(config.telegramChatId, text.slice(0, 4000));
      };
    }
  } else {
    console.log('[telegram] disabled (no TELEGRAM_BOT_TOKEN)');
  }

  if (process.stdin.isTTY) {
    startCli(agent);
  }

  const server = await startServer({ agent, memory, engine });

  let shuttingDown = false;
  const shutdown = async () => {
    if (shuttingDown) return;
    shuttingDown = true;
    console.log('\nShutting down...');
    engine.stopSchedules();
    await server.close();
    if (bot) {
      try {
        await bot.stop();
      } catch {
        // ignore
      }
    }
    memory.close();
    process.exit(0);
  };

  process.on('SIGINT', () => void shutdown());
  process.on('SIGTERM', () => void shutdown());

  console.log(`[agent] model: ${config.model}`);
  console.log(`[workflows] loaded: ${engine.list().map((workflow) => workflow.name).join(', ') || 'none'}`);
}

main().catch((error) => {
  console.error('[fatal]', error);
  process.exit(1);
});
