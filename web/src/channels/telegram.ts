import { Bot } from 'grammy';
import type { AgentRunner } from '../agent/agent.js';

export function startTelegram(token: string, agent: AgentRunner): Bot {
  const bot = new Bot(token);

  bot.on('message:text', async (ctx) => {
    const session = `telegram:${ctx.chat.id}`;
    try {
      await ctx.replyWithChatAction('typing');
      const answer = await agent(session, ctx.message.text);
      const safe = answer.length > 4000 ? `${answer.slice(0, 4000)}...` : answer;
      await ctx.reply(safe);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      await ctx.reply(`Error: ${message}`);
    }
  });

  bot.catch((error) => {
    console.error('[telegram]', error.message);
  });

  void bot
    .start({
      onStart: (info) => console.log(`[telegram] bot @${info.username} started`),
    })
    .catch((error) => {
      console.error('[telegram] failed to start:', error);
    });

  return bot;
}
