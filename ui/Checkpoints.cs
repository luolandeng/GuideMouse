using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;

partial class Guide
{
    // One foreground surface and one job for the whole plan. No synthetic retry.
    sealed class CheckMiss : Exception {}
    List<object> verified;
    Request failedRegion;

    void ValidateCheckpoint(Request step, bool last)
    {
        if (step.target != null && (step.op != "click" || step.button != "left"))
            throw new ArgumentException("只能核对单击目标。");
        foreach (var label in new[] { step.target, step.check == null ? null : step.check.label })
            if (label != null && (String.IsNullOrWhiteSpace(label) || label.Trim() == "change" ||
                                  label.Length > 80 || label.Any(Char.IsControl)))
                throw new ArgumentException("检查需要明确的可见文字。");
        if (step.check == null) return;
        var box = CaptureArea(step.check);
        if (last || step.check.label == null || step.check.x2 == 0 || (long)box.Width*box.Height > 1500000)
            throw new ArgumentException("中间步骤需明确标注文字和区域。末步请使用 wait_for。");
        step.check.wait_for = step.check.label.Trim();
    }

    async Task VerifyClickTarget(Request step)
    {
        var box = new Request { x = Math.Max(0, step.x-150), y = Math.Max(0, step.y-36),
                                x2 = Math.Min(sw, step.x+150), y2 = Math.Min(sh, step.y+36),
                                wait_for = step.target.Trim() };
        await CheckLabel(box, null, step);
    }

    async Task CheckLabel(Request box, byte[] baseline, Request point)
    {
        Check();
        using (var image = await Observe(box, observed, baseline, point))
        {
            Check();
            verified.Add(new { step = currentStep, kind = point == null ? "after" : "target",
                               label = box.wait_for, observation.state, observation.wait_ms });
            if (observation.state != "matched")
            {
                failedRegion = box;
                throw new CheckMiss();
            }
        }
    }

    async Task<string> GuardedSequence(Request plan)
    {
        verified = new List<object>();
        failedRegion = null;
        try
        {
            try { return await CheckedSteps(plan); }
            catch (CheckMiss) { /* Return only the failed region, with no retries. */ }
            await RespectPause();
            Check();
            observation.checks = verified;
            var crop = new Request { x = failedRegion.x, y = failedRegion.y,
                                     x2 = failedRegion.x2, y2 = failedRegion.y2 };
            return await Capture(crop);
        }
        finally { verified = null; failedRegion = null; }
    }

    async Task<string> CheckedSteps(Request plan)
    {
        byte[] baseline = null;
        for (int i = 0; i < plan.steps.Length; i++)
        {
            await RespectPause();
            Check();
            bool course = plan.expectedWindow != 0 && plan.steps.Length == 1;
            currentStep = course ? plan.step : i+1;
            totalSteps = course ? plan.total : plan.steps.Length;
            var item = plan.steps[i];
            var box = i+1 == plan.steps.Length ? plan : item.check;
            baseline = null;
            if (box != null && box.wait_for != null)
            {
#if QA
                if (quietTest && fixtureFolder != null) fixtureTimer.Reset();
#endif
                using (var before = await Grab(CaptureArea(box), observed))
                    baseline = FramePixels(before);
                await RespectPause();
                Check();
            }
            await Execute(item);
            Check();
            completed++;
            if (shared && (item.op == "click" || item.op == "drag" || item.op == "fill"))
                observed = new Surface(GetForegroundWindow());
            if (item.check != null)
                await CheckLabel(item.check, baseline, null);
        }
        await RespectPause();
        Check();
        if (plan.capture == false) return null;
        var png = await Capture(plan, baseline);
        if (verified == null) return png;
        if (plan.wait_for == null)
            observation = new Observation { state = "completed", origin = new[] {plan.x,plan.y},
                completed = completed, next = "Inspect final crop." };
        observation.checks = verified;
        return png;
    }
}
