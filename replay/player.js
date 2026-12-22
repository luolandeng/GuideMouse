(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const clips = JSON.parse($("media").textContent);
  $("media").remove();
  const video = $("video"), player = $("player"), seek = $("seek"), guide = $("guide");
  const nav = Array.from(document.querySelectorAll("nav button"));
  const rates = [1, 1.25, 1.5, 2, 0.5, 0.75];
  const originalMessage = $("message").textContent;
  const clock = seconds => [Math.floor(seconds / 60), Math.floor(seconds % 60)]
    .map(n => String(n).padStart(2, "0")).join(":");
  const icon = (node, name) => node.querySelector("use").setAttribute("href", "#i-" + name);
  let selected = -1, step = -1, rate = 0, copyTimer, url, frame;
  let stepButtons = [];

  function toVideoUrl(base64) {
    const binary = atob(base64);
    const buffer = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) buffer[i] = binary.charCodeAt(i);
    return URL.createObjectURL(new Blob([buffer], { type: "video/mp4" }));
  }

  function refresh() {
    const clip = clips[selected];
    const t = Math.max(0, video.currentTime || 0);
    const total = Number.isFinite(video.duration) ? video.duration : clip.duration;
    seek.max = String(total);
    const end = video.ended || total - t < 0.01;
    seek.value = String(t);
    seek.style.setProperty("--fill", Math.min(100, t / total * 100) + "%");
    const now = clock(end ? Math.round(total) : t);
    if ($("now").textContent !== now) {
      $("now").textContent = now;
      seek.setAttribute("aria-valuetext", now);
    }
    let current = 0;
    clip.steps.forEach(([at], i) => { if (at <= t + 0.001) current = i; });
    if (step !== current) {
      step = current;
      stepButtons.forEach((button, i) => {
        if (i === step) button.setAttribute("aria-current", "step");
        else button.removeAttribute("aria-current");
      });
      const last = step === stepButtons.length - 1;
      $("next").disabled = last;
      $("next").title = last ? "已经是最后一步" : "下一步";
    }
  }

  function renderClock() {
    cancelAnimationFrame(frame);
    refresh();
    if (!video.paused && !document.hidden) frame = requestAnimationFrame(renderClock);
  }

  function sync() {
    const paused = video.paused || video.ended;
    const action = paused ? (video.ended ? "重播" : "播放") : "暂停";
    icon($("play"), paused ? "play" : "pause");
    $("play").setAttribute("aria-label", action);
    $("play").title = action + " (空格)";
    renderClock();
  }

  async function play() {
    try {
      await video.play();
    } catch (err) {
      if (err.name === "AbortError") return;
      if (err.name === "NotAllowedError") {
        $("message").textContent = "请单击播放按钮继续。";
      } else {
        $("videoError").hidden = false;
      }
    }
  }

  function toggle() {
    if (!video.paused) video.pause();
    else {
      if (video.ended) video.currentTime = 0;
      play();
    }
  }

  function goTo(n) {
    const steps = clips[selected].steps;
    if (n < 0) n = 0;
    if (n >= steps.length) return;
    video.currentTime = steps[n][0];
    refresh();
    play();
    if (matchMedia("(max-width: 1000px)").matches &&
        (player.getBoundingClientRect().top < 0 || player.getBoundingClientRect().bottom > innerHeight)) {
      player.scrollIntoView({block:"start", behavior:matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth"});
    }
  }

  function resetCopy() {
    clearTimeout(copyTimer);
    $("copy").classList.remove("success");
    $("copy").querySelector("span").textContent = "复制教学指令";
    icon($("copy"), "copy");
    $("message").textContent = originalMessage;
  }

  function selectClip(i) {
    if (selected === i) return;
    const clip = clips[i];
    video.pause();
    selected = i;
    step = -1;
    resetCopy();
    $("videoError").hidden = true;
    $("heading").textContent = clip.title;
    $("heading").classList.toggle("wide", i === 1);
    $("summary").textContent = clip.summary;
    $("prompt").value = clip.prompt;
    $("duration").textContent = clock(Math.round(clip.duration));
    player.style.setProperty("--film-bg", clip.background);
    player.style.setProperty("--ratio", clip.ratio);
    nav.forEach((button, pos) => {
      if (pos === i) button.setAttribute("aria-current","true");
      else button.removeAttribute("aria-current");
    });
    $("chapters").replaceChildren();
    stepButtons = clip.steps.map(([at, title], pos) => {
      const li = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "step";
      const index = document.createElement("span");
      index.className = "index";
      index.textContent = pos + 1;
      const label = document.createElement("span");
      label.className = "label";
      const time = document.createElement("time");
      time.dateTime = "PT" + at + "S";
      time.textContent = clock(at);
      label.append(title, time);
      button.append(index, label);
      button.setAttribute("aria-label", "第 " + (pos + 1) + " 步，" + title + "，" + clock(at));
      button.addEventListener("click", () => goTo(pos));
      li.append(button);
      $("chapters").append(li);
      return button;
    });
    const previous = url;
    url = toVideoUrl(clip.mp4);
    video.poster = "data:image/png;base64," + clip.png;
    video.src = url;
    video.setAttribute("aria-label", clip.title);
    video.defaultPlaybackRate = rates[rate];
    video.load();
    video.playbackRate = rates[rate];
    if (previous) URL.revokeObjectURL(previous);
    sync();
  }

  function showHelp(selectText = false) {
    video.pause();
    guide.showModal();
    if (selectText) {
      $("prompt").focus();
      $("prompt").select();
    }
  }

  async function copy() {
    const source = selected;
    const text = clips[source].prompt;
    let ok = false;
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch {
      const buffer = document.createElement("textarea");
      buffer.value = text;
      Object.assign(buffer.style, {position:"fixed", top:"0", left:"-9999px", opacity:"0"});
      document.body.append(buffer);
      buffer.select();
      try { ok = document.execCommand("copy"); } catch { ok = false; }
      buffer.remove();
      $("copy").focus({preventScroll:true});
    }
    if (selected !== source) return;
    if (!ok) {
      showHelp(true);
      return;
    }
    clearTimeout(copyTimer);
    icon($("copy"), "check");
    $("copy").querySelector("span").textContent = "已复制";
    $("copy").classList.add("success");
    $("message").textContent = source === 2 ? "这条指令只使用独立指针。" : "发送后允许本次教学用系统键鼠。";
    copyTimer = setTimeout(resetCopy, 2900);
  }

  function screenState() {
    const active = !!document.fullscreenElement || player.classList.contains("expanded");
    const label = active ? "退出全屏" : "全屏";
    icon($("fullscreen"),active ? "shrink" : "screen");
    $("fullscreen").setAttribute("aria-label",label);
    $("fullscreen").title = label + " (F)";
  }
  async function fullscreen() {
    if (document.fullscreenElement) {
      await document.exitFullscreen().catch(() => {});
    } else if (player.classList.contains("expanded")) {
      player.classList.remove("expanded");
    } else {
      try { await player.requestFullscreen(); }
      catch { player.classList.add("expanded"); }
    }
    screenState();
  }
  nav.forEach((button,i) => button.addEventListener("click", () => selectClip(i)));
  video.addEventListener("click", toggle);
  ["pause","playing","ended","loadedmetadata"].forEach(event => video.addEventListener(event, sync));
  ["seeking","seeked","timeupdate"].forEach(event => video.addEventListener(event, refresh));
  video.addEventListener("error", () => { $("videoError").hidden = false; });
  $("play").addEventListener("click", toggle);
  $("prev").addEventListener("click", () => goTo(step - 1));
  $("next").addEventListener("click", () => goTo(step + 1));
  $("rate").addEventListener("click", () => {
    rate = (rate + 1) % rates.length;
    video.defaultPlaybackRate = video.playbackRate = rates[rate];
    $("rate").textContent = rates[rate] + "×";
    $("rate").setAttribute("aria-label", "切换倍速，当前 " + rates[rate] + " 倍");
  });
  seek.addEventListener("input", () => { video.currentTime = Number(seek.value); refresh(); });
  $("help").addEventListener("click", () => showHelp());
  $("close").addEventListener("click", () => guide.close());
  guide.addEventListener("click", e => {
    if(e.target !== guide) return;
    const bounds = guide.getBoundingClientRect();
    if (e.clientX < bounds.left || e.clientX > bounds.right || e.clientY < bounds.top || e.clientY > bounds.bottom) guide.close();
  });
  $("copy").addEventListener("click", copy);
  $("fullscreen").addEventListener("click", fullscreen);
  document.addEventListener("fullscreenchange", screenState);
  document.addEventListener("visibilitychange", renderClock);
  // A pointer-clicked chapter remains focused. Keep Space bound to transport in
  // that case, but respect standard Space activation when a user explicitly tabs.
  let tabNavigation = false;
  document.addEventListener("pointerdown", () => { tabNavigation = false; }, true);
  document.addEventListener("keydown", e => {
    if (e.key === "Tab") tabNavigation = true;
    if (guide.open || e.altKey || e.ctrlKey || e.metaKey || e.isComposing) return;
    if (e.key === "Escape" && player.classList.contains("expanded")) {
      fullscreen();
    } else if (e.key.toLowerCase() === "f") {
      e.preventDefault();
      if (!e.repeat) fullscreen();
    } else if (e.code === "Space" && !(tabNavigation && e.target.closest("button"))) {
      e.preventDefault();
      if (!e.repeat) toggle();
    } else if (["ArrowLeft","ArrowRight"].includes(e.key)) {
      e.preventDefault();
      video.currentTime = Math.min(clips[selected].duration,Math.max(0,video.currentTime + (e.key === "ArrowLeft" ? -3 : 3)));
      refresh();
    }
  });
  selectClip(0);
})();
