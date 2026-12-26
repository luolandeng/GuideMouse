// Local DeepSeek Harness MCP integration. No provider, API keys or model calls.
// Default uses the offline host. --live uses only virtual, non-interactive explanations.
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = process.env.GM_ROOT || fileURLToPath(new URL('../', import.meta.url));
const profile = process.env.DSH_PROFILE_ROOT || join(homedir(), '.dsh', 'profiles');
const req = createRequire(resolve(profile, 'package.json'));
const load = name => import(pathToFileURL(req.resolve('@deepseek-ai/' + name)));
const [{ Context }, { SystemPrompt }, { ToolRuntime }, client] = await Promise.all(
  ['cordis', 'dsh-system-prompt', 'dsh-tools', 'dsh-mcp-client'].map(load)
);
const live = process.argv.includes('--live');
const script = join(root, live ? 'server.py' : 'tests/offline_server.py');

async function connect(lite, test) {
  const ctx = new Context();
  try {
    await ctx.plugin(SystemPrompt, {});
    await ctx.plugin(ToolRuntime, { mode: 'native' });
    await ctx.plugin(client, {
      serverName: 'guidemouse', transport: 'stdio', cwd: root,
      command: process.env.GM_PYTHON || 'python',
      args: ['-X', 'utf8', script, ...(lite ? ['--lite'] : [])],
      toolCallTimeoutMs: 20000, failOnStartupError: true
    });
    const call = async (tool, args = {}) => {
      const name = 'mcp__guidemouse__' + tool;
      const definition = ctx.tools.get(name);
      assert.ok(definition, name);
      const result = await definition.execute(args, {
        name, callId: crypto.randomUUID(), signal: AbortSignal.timeout(24000)
      });
      return result.structuredContent ?? JSON.parse(result.content[0].text);
    };
    const start = await call('start', { pointer: 'virtual', compact: true });
    assert.equal(start.pointer, 'virtual');
    return await test(call);
  } finally {
    // Tear down the transport and its child process, including any in-memory tickets.
    await ctx.fiber.dispose();
  }
}

const courseName = 'DSH reconnect ' + crypto.randomUUID();
const first = await connect(false, async call => {
  const plan = await call('course', {
    action: 'new', name: courseName,
    steps: [
      { op: 'explain', text: '第一步，记下当前进度。', seconds: 0.3 },
      { op: 'explain', text: '第二步，重连后从这里继续。', seconds: 0.3 }
    ]
  });
  const { course_id, ticket } = plan;
  const result = await call('course', { action: 'resume', course_id, ticket });
  assert.equal(result.done, 1);
  const check = await call('course', { action: 'check', course_id });
  return { course_id, ticket: check.ticket };
});
await connect(true, async call => {
  const course_id = first.course_id;
  try {
    await assert.rejects(call('course', { action: 'resume', ...first }), /ticket/);
    const list = await call('course', { action: 'list', name: courseName });
    assert.equal(list.courses.length, 1);
    assert.equal(list.courses[0].course_id, course_id);
    assert.ok(!('next' in list.courses[0]));
    const plan = await call('course', { action: 'check', name: courseName });
    assert.equal(plan.course_id, course_id);
    assert.equal(plan.done, 1);
    assert.equal(plan.next_step, 2);
    assert.equal(plan.allowed, 'resume');
    const result = await call('course', { action: 'resume', course_id, ticket: plan.ticket });
    assert.equal(result.done, 2);
    assert.deepEqual(result.batch, { done_before: 1, confirmed_count: 1, confirmed_steps: [2] });
    assert.equal(result.next_step, null);
    assert.equal(result.state, 'complete');
    const state = await call('control', { action: 'status' });
    assert.deepEqual([state.step, state.total], [2, 2]);
    console.log('PASS DSH MCP full -> lite, stale ticket rejected, 1/2 -> 2/2', live ? 'virtual' : 'offline');
  } finally {
    await call('course', { action: 'forget', course_id });
    await call('stop');
  }
});
