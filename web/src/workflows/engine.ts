import fs from 'node:fs';
import path from 'node:path';
import YAML from 'yaml';
import { Cron } from 'croner';
import { config } from '../config.js';
import type { AgentRunner } from '../agent/agent.js';
import type { Memory } from '../agent/memory.js';

export type WorkflowStep =
  | { action: 'agent'; prompt: string }
  | { action: 'http'; method?: string; url: string; body?: unknown; headers?: Record<string, string> }
  | { action: 'note'; content: string }
  | { action: 'telegram'; message: string };

export type WorkflowDef = {
  name: string;
  description?: string;
  schedule?: string;
  steps: WorkflowStep[];
};

export type WorkflowSummary = {
  name: string;
  description: string;
  schedule: string;
};

export type EngineDeps = {
  workflowsDir: string;
  memory: Memory;
  runAgent: AgentRunner;
  notify?: (text: string) => Promise<void>;
};

function render(template: string, outputs: string[]): string {
  return template
    .replace(/\{\{\s*steps\.(\d+)\.output\s*\}\}/g, (_match, index: string) => outputs[Number(index)] ?? '')
    .replace(/\{\{\s*now\s*\}\}/g, new Date().toISOString());
}

export class WorkflowEngine {
  private workflows = new Map<string, WorkflowDef>();
  private crons: Cron[] = [];
  private deps: EngineDeps;

  constructor(deps: EngineDeps) {
    this.deps = deps;
  }

  load(): void {
    this.workflows.clear();

    if (!fs.existsSync(this.deps.workflowsDir)) {
      return;
    }

    for (const file of fs.readdirSync(this.deps.workflowsDir)) {
      if (!/\.ya?ml$/i.test(file)) {
        continue;
      }

      const raw = fs.readFileSync(path.join(this.deps.workflowsDir, file), 'utf8');
      const parsed = YAML.parse(raw) as WorkflowDef | null;

      if (!parsed?.name || !Array.isArray(parsed.steps) || parsed.steps.length === 0) {
        console.warn(`[workflows] skipping invalid workflow file: ${file}`);
        continue;
      }

      this.workflows.set(parsed.name, parsed);
    }
  }

  list(): WorkflowSummary[] {
    return [...this.workflows.values()].map((workflow) => ({
      name: workflow.name,
      description: workflow.description ?? '',
      schedule: workflow.schedule ?? '',
    }));
  }

  get(name: string): WorkflowDef | undefined {
    return this.workflows.get(name);
  }

  startSchedules(): void {
    this.stopSchedules();

    for (const workflow of this.workflows.values()) {
      if (!workflow.schedule) {
        continue;
      }

      try {
        const cron = new Cron(workflow.schedule, { timezone: config.timezone }, () => {
          void this.run(workflow.name, 'schedule').catch((error) => {
            console.error(`[workflows] scheduled run failed for ${workflow.name}:`, error);
          });
        });
        this.crons.push(cron);
      } catch (error) {
        console.warn(`[workflows] invalid schedule for ${workflow.name}:`, error);
      }
    }
  }

  stopSchedules(): void {
    for (const cron of this.crons) {
      cron.stop();
    }
    this.crons = [];
  }

  async run(name: string, trigger = 'manual'): Promise<string> {
    const workflow = this.workflows.get(name);
    if (!workflow) {
      throw new Error(`Unknown workflow: ${name}`);
    }

    const startedAt = new Date().toISOString();
    const outputs: string[] = [];

    try {
      for (const step of workflow.steps) {
        outputs.push(await this.runStep(workflow, step, outputs));
      }

      const output = outputs.at(-1) ?? '';
      this.deps.memory.logRun({
        workflow: name,
        trigger,
        status: 'success',
        output,
        startedAt,
        finishedAt: new Date().toISOString(),
      });
      return output;
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      this.deps.memory.logRun({
        workflow: name,
        trigger,
        status: 'error',
        output: message,
        startedAt,
        finishedAt: new Date().toISOString(),
      });
      throw error;
    }
  }

  private async runStep(workflow: WorkflowDef, step: WorkflowStep, outputs: string[]): Promise<string> {
    switch (step.action) {
      case 'agent': {
        return this.deps.runAgent(`workflow:${workflow.name}`, render(step.prompt, outputs));
      }

      case 'http': {
        const url = render(step.url, outputs);
        const headers: Record<string, string> = { ...(step.headers ?? {}) };
        let body: string | undefined;

        if (step.body !== undefined) {
          body = typeof step.body === 'string' ? step.body : JSON.stringify(step.body);
          headers['content-type'] ??= 'application/json';
        }

        const response = await fetch(url, {
          method: step.method ?? 'GET',
          headers,
          body,
          signal: AbortSignal.timeout(20_000),
        });

        if (!response.ok) {
          throw new Error(`HTTP ${response.status} for ${url}`);
        }

        return (await response.text()).slice(0, 8000);
      }

      case 'note': {
        this.deps.memory.saveNote(render(step.content, outputs));
        return 'Note saved.';
      }

      case 'telegram': {
        if (!this.deps.notify) {
          throw new Error('Telegram is not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.');
        }
        await this.deps.notify(render(step.message, outputs));
        return 'Message sent to Telegram.';
      }

      default:
        throw new Error('Unknown workflow action');
    }
  }
}
