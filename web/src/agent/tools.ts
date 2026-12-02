import { config } from '../config.js';
import type { ToolDefinition } from './ollama.js';
import type { Memory } from './memory.js';

export type Tool = {
  definition: ToolDefinition;
  execute: (args: Record<string, unknown>) => Promise<string>;
};

export class ToolRegistry {
  private tools = new Map<string, Tool>();

  register(tool: Tool): void {
    this.tools.set(tool.definition.function.name, tool);
  }

  definitions(): ToolDefinition[] {
    return [...this.tools.values()].map((tool) => tool.definition);
  }

  async execute(name: string, args: Record<string, unknown>): Promise<string> {
    const tool = this.tools.get(name);
    if (!tool) {
      return `Error: unknown tool "${name}"`;
    }

    try {
      return await tool.execute(args ?? {});
    } catch (error) {
      return `Error: ${error instanceof Error ? error.message : String(error)}`;
    }
  }
}

export function timeTool(): Tool {
  return {
    definition: {
      type: 'function',
      function: {
        name: 'get_current_time',
        description: 'Get the current date and time in the user timezone.',
        parameters: { type: 'object', properties: {} },
      },
    },
    execute: async () => {
      return new Intl.DateTimeFormat('en-IN', {
        dateStyle: 'full',
        timeStyle: 'long',
        timeZone: config.timezone,
      }).format(new Date());
    },
  };
}

export function noteTools(memory: Memory): Tool[] {
  return [
    {
      definition: {
        type: 'function',
        function: {
          name: 'save_note',
          description: 'Save a note or piece of information for later.',
          parameters: {
            type: 'object',
            properties: {
              content: { type: 'string', description: 'The note content to save.' },
            },
            required: ['content'],
          },
        },
      },
      execute: async (args) => {
        const content = String(args.content ?? '').trim();
        if (!content) {
          throw new Error('content is required');
        }
        const id = memory.saveNote(content);
        return `Saved note #${id}.`;
      },
    },
    {
      definition: {
        type: 'function',
        function: {
          name: 'list_notes',
          description: 'List the most recently saved notes, newest first.',
          parameters: {
            type: 'object',
            properties: {
              limit: { type: 'number', description: 'How many notes to return (default 10).' },
            },
          },
        },
      },
      execute: async (args) => {
        const limit = Number(args.limit ?? 10);
        const notes = memory.listNotes(Number.isFinite(limit) ? Math.min(Math.max(limit, 1), 50) : 10);
        if (notes.length === 0) {
          return 'No notes saved yet.';
        }
        return notes.map((note) => `#${note.id} (${note.createdAt}): ${note.content}`).join('\n');
      },
    },
  ];
}

export function webFetchTool(): Tool {
  return {
    definition: {
      type: 'function',
      function: {
        name: 'web_fetch',
        description: 'Fetch a public web page or API and return its readable text content.',
        parameters: {
          type: 'object',
          properties: {
            url: { type: 'string', description: 'The http or https URL to fetch.' },
          },
          required: ['url'],
        },
      },
    },
    execute: async (args) => {
      const url = new URL(String(args.url ?? ''));
      if (url.protocol !== 'http:' && url.protocol !== 'https:') {
        throw new Error('Only http and https URLs are allowed');
      }

      const response = await fetch(url, {
        headers: { 'user-agent': 'Dexter/0.1 (+local agent)' },
        signal: AbortSignal.timeout(20_000),
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status} for ${url.toString()}`);
      }

      const contentType = response.headers.get('content-type') ?? '';
      const body = await response.text();

      if (contentType.includes('json')) {
        return body.slice(0, 8000);
      }

      const text = body
        .replace(/<script[\s\S]*?<\/script>/gi, ' ')
        .replace(/<style[\s\S]*?<\/style>/gi, ' ')
        .replace(/<[^>]+>/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();

      return text.slice(0, 8000);
    },
  };
}
