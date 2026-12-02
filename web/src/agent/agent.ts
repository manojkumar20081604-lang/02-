import { config } from '../config.js';
import { chat, type ChatMessage } from './ollama.js';
import type { Memory } from './memory.js';
import type { ToolRegistry } from './tools.js';

const MAX_STEPS = 8;

function systemPrompt(): string {
  const now = new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'full',
    timeStyle: 'short',
    timeZone: config.timezone,
  }).format(new Date());

  return `You are Dexter, a personal AI assistant and workflow automation agent for ${config.ownerName}.
You run locally on the user's machine. You can chat, remember context, take notes, fetch web pages, and run automations.
Current time: ${now} (${config.timezone}).

Rules:
- Be concise and practical. Answer directly.
- Use tools when they help; never invent tool results.
- When a task matches an available workflow, prefer running the workflow.
- Do not claim you did something unless a tool result confirms it.`;
}

export type AgentRunner = (session: string, text: string) => Promise<string>;

export function createAgent(memory: Memory, registry: ToolRegistry): AgentRunner {
  return async (session, text) => {
    const history = memory.getHistory(session, 24);

    const messages: ChatMessage[] = [
      { role: 'system', content: systemPrompt() },
      ...history.map(
        (message): ChatMessage => ({ role: message.role, content: message.content }),
      ),
      { role: 'user', content: text },
    ];

    for (let step = 0; step < MAX_STEPS; step++) {
      const reply = await chat(messages, registry.definitions());
      messages.push(reply);

      if (!reply.tool_calls || reply.tool_calls.length === 0) {
        const answer = reply.content.trim() || '(no response)';
        memory.addMessage(session, 'user', text);
        memory.addMessage(session, 'assistant', answer);
        return answer;
      }

      for (const call of reply.tool_calls) {
        const result = await registry.execute(call.function.name, call.function.arguments);
        messages.push({ role: 'tool', tool_name: call.function.name, content: result });
      }
    }

    return 'I could not finish that within the step limit. Try breaking it into smaller tasks.';
  };
}
