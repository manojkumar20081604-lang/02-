import { config } from '../config.js';

export type ToolCall = {
  function: {
    name: string;
    arguments: Record<string, unknown>;
  };
};

export type ChatMessage =
  | { role: 'system' | 'user'; content: string }
  | { role: 'assistant'; content: string; tool_calls?: ToolCall[] }
  | { role: 'tool'; content: string; tool_name: string };

export type ToolDefinition = {
  type: 'function';
  function: {
    name: string;
    description: string;
    parameters: Record<string, unknown>;
  };
};

const TIMEOUT_MS = 180_000;

export async function chat(messages: ChatMessage[], tools: ToolDefinition[]): Promise<ChatMessage & { role: 'assistant' }> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);

  try {
    const response = await fetch(`${config.ollamaUrl}/api/chat`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        model: config.model,
        messages,
        tools,
        stream: false,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new Error(`Ollama returned ${response.status}: ${await response.text()}`);
    }

    const data = (await response.json()) as { message: ChatMessage };
    const message = data.message;
    if (!message || message.role !== 'assistant') {
      throw new Error('Ollama returned an unexpected response');
    }
    return { ...message, content: message.content ?? '' };
  } finally {
    clearTimeout(timer);
  }
}

export async function ollamaStatus(): Promise<{ ok: boolean; models: string[]; error?: string }> {
  try {
    const response = await fetch(`${config.ollamaUrl}/api/tags`, {
      signal: AbortSignal.timeout(5_000),
    });
    if (!response.ok) {
      return { ok: false, models: [], error: `HTTP ${response.status}` };
    }
    const data = (await response.json()) as { models?: Array<{ name: string }> };
    return { ok: true, models: (data.models ?? []).map((model) => model.name) };
  } catch (error) {
    return { ok: false, models: [], error: error instanceof Error ? error.message : String(error) };
  }
}
