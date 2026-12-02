import 'dotenv/config';
import path from 'node:path';

export const config = {
  ollamaUrl: (process.env.OLLAMA_URL ?? 'http://127.0.0.1:11434').replace(/\/$/, ''),
  model: process.env.OLLAMA_MODEL ?? 'qwen3:8b',
  port: Number(process.env.PORT ?? 3000),
  ownerName: process.env.OWNER_NAME ?? 'friend',
  timezone: process.env.TIMEZONE ?? 'Asia/Kolkata',
  telegramToken: process.env.TELEGRAM_BOT_TOKEN?.trim() ?? '',
  telegramChatId: process.env.TELEGRAM_CHAT_ID?.trim() ?? '',
  dataDir: path.resolve(process.env.DATA_DIR ?? 'data'),
  workflowsDir: path.resolve(process.env.WORKFLOWS_DIR ?? 'workflows'),
};
