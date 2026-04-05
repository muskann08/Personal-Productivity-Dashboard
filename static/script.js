const toggle = document.querySelector("[data-nav-toggle]");
const sidebar = document.querySelector("[data-sidebar]");
const sidebarCollapse = document.querySelector("[data-sidebar-collapse]");
const themeToggles = document.querySelectorAll("[data-theme-toggle]");
const notificationToggle = document.querySelector("[data-notification-toggle]");
const notificationPanel = document.querySelector("[data-notification-panel]");
const notificationCount = document.querySelector("[data-notification-count]");
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const getCssVar = (name) => getComputedStyle(document.body).getPropertyValue(name).trim();

const toastHost = document.createElement("div");
toastHost.className = "toast-host";
document.body.appendChild(toastHost);

const showToast = (message, kind = "info") => {
  if (!message) return;
  const toast = document.createElement("div");
  toast.className = `toast toast--${kind}`;
  toast.textContent = message;
  toastHost.appendChild(toast);
  requestAnimationFrame(() => toast.classList.add("is-visible"));
  window.setTimeout(() => {
    toast.classList.remove("is-visible");
    window.setTimeout(() => toast.remove(), 220);
  }, 3600);
};

if (toggle && sidebar) {
  toggle.addEventListener("click", () => sidebar.classList.toggle("is-open"));
}

document.querySelectorAll(".sidebar-link").forEach((link) => {
  link.addEventListener("click", () => {
    if (window.innerWidth <= 860) sidebar?.classList.remove("is-open");
  });
});

if (sidebar && sidebarCollapse) {
  const saved = localStorage.getItem("ppd-sidebar-collapsed");
  if (saved === "true") {
    sidebar.classList.add("is-collapsed");
    document.body.classList.add("sidebar-collapsed");
  }

  sidebarCollapse.addEventListener("click", () => {
    sidebar.classList.toggle("is-collapsed");
    document.body.classList.toggle("sidebar-collapsed");
    localStorage.setItem("ppd-sidebar-collapsed", sidebar.classList.contains("is-collapsed"));
  });
}

const savedTheme = localStorage.getItem("ppd-theme");
document.body.dataset.theme = savedTheme === "dark" || savedTheme === "light" ? savedTheme : "light";
themeToggles.forEach((button) => {
  button.addEventListener("click", () => {
    const nextTheme = document.body.dataset.theme === "light" ? "dark" : "light";
    document.body.dataset.theme = nextTheme;
    localStorage.setItem("ppd-theme", nextTheme);
  });
});

document.querySelectorAll(".field input, .field textarea, .field select").forEach((input) => {
  const field = input.closest(".field");
  if (!field) return;
  input.addEventListener("focus", () => field.classList.add("is-focused"));
  input.addEventListener("blur", () => field.classList.remove("is-focused"));
});

document.querySelectorAll(".btn, .menu-button, .theme-toggle, .settings-toggle, .notification-box").forEach((button) => {
  button.addEventListener("pointerdown", (event) => {
    if (reducedMotion) return;
    const ripple = document.createElement("span");
    const size = Math.max(button.clientWidth, button.clientHeight);
    const rect = button.getBoundingClientRect();
    ripple.className = "button-ripple";
    ripple.style.width = `${size}px`;
    ripple.style.height = `${size}px`;
    ripple.style.left = `${event.clientX - rect.left - size / 2}px`;
    ripple.style.top = `${event.clientY - rect.top - size / 2}px`;
    button.appendChild(ripple);
    requestAnimationFrame(() => ripple.classList.add("is-active"));
    window.setTimeout(() => ripple.remove(), 550);
  });
});

const closeNotificationPanel = () => {
  if (!notificationPanel || !notificationToggle) return;
  notificationPanel.hidden = true;
  notificationPanel.classList.remove("is-open");
  notificationToggle.setAttribute("aria-expanded", "false");
};

if (notificationToggle && notificationPanel) {
  notificationToggle.addEventListener("click", (event) => {
    event.preventDefault();
    const isHidden = notificationPanel.hidden;
    notificationPanel.hidden = !isHidden ? true : false;
    notificationPanel.classList.toggle("is-open", isHidden);
    notificationToggle.setAttribute("aria-expanded", String(isHidden));
  });

  document.addEventListener("click", (event) => {
    if (!notificationPanel.contains(event.target) && !notificationToggle.contains(event.target)) {
      closeNotificationPanel();
    }
  });
}

if (notificationCount && notificationCount.textContent.trim() !== "0") {
  notificationCount.classList.add("is-active");
}

window.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeNotificationPanel();
});

const revealItems = Array.from(document.querySelectorAll(".page-content > *"));
if (revealItems.length) {
  if (reducedMotion || !("IntersectionObserver" in window)) {
    revealItems.forEach((item) => item.classList.add("is-visible"));
  } else {
    const revealObserver = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-visible");
        revealObserver.unobserve(entry.target);
      });
    }, { threshold: 0.08 });
    revealItems.forEach((item, index) => {
      item.style.transitionDelay = `${Math.min(index * 70, 280)}ms`;
      revealObserver.observe(item);
    });
  }
}

const animateNumericText = (element) => {
  if (!element || element.dataset.animated === "true") return;
  const text = (element.textContent || "").trim();
  const match = text.match(/^(\D*)(\d+)(.*)$/);
  if (!match) return;
  const [, prefix, numericPart, suffix] = match;
  const target = Number.parseInt(numericPart, 10);
  if (Number.isNaN(target)) return;

  if (reducedMotion) {
    element.dataset.animated = "true";
    return;
  }

  const duration = 900;
  const start = performance.now();
  const step = (now) => {
    const progress = Math.min((now - start) / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 3);
    element.textContent = `${prefix}${Math.round(target * eased)}${suffix}`;
    if (progress < 1) {
      requestAnimationFrame(step);
    } else {
      element.textContent = text;
      element.dataset.animated = "true";
    }
  };
  requestAnimationFrame(step);
};

document.querySelectorAll("[data-count-up]").forEach(animateNumericText);

document.querySelectorAll(".progress__fill").forEach((fill) => {
  const targetWidth = fill.style.width;
  fill.dataset.targetWidth = targetWidth;
  fill.style.width = reducedMotion ? targetWidth : "0";
  if (!reducedMotion) {
    requestAnimationFrame(() => {
      fill.style.width = fill.dataset.targetWidth || "0";
    });
  }
});

document.querySelectorAll(".chart-bar__fill").forEach((fill) => {
  const targetHeight = fill.style.height;
  fill.dataset.targetHeight = targetHeight;
  fill.style.height = reducedMotion ? targetHeight : "12px";
  if (!reducedMotion) {
    requestAnimationFrame(() => {
      fill.style.height = fill.dataset.targetHeight || "12px";
    });
  }
});

document.querySelectorAll(".flash").forEach((flash) => {
  showToast(flash.textContent.trim(), flash.classList.contains("flash--error") ? "error" : flash.classList.contains("flash--success") ? "success" : "info");
  flash.remove();
});

let draggedTask = null;
document.querySelectorAll("[data-task-card]").forEach((card) => {
  card.addEventListener("dragstart", () => {
    draggedTask = card;
    card.classList.add("is-dragging");
  });
  card.addEventListener("dragend", () => {
    card.classList.remove("is-dragging");
    draggedTask = null;
  });
});

document.querySelectorAll("[data-drop-zone]").forEach((zone) => {
  zone.addEventListener("dragover", (event) => {
    event.preventDefault();
    zone.classList.add("is-drag-over");
  });
  zone.addEventListener("dragleave", () => zone.classList.remove("is-drag-over"));
  zone.addEventListener("drop", async (event) => {
    event.preventDefault();
    zone.classList.remove("is-drag-over");
    if (!draggedTask) return;
    const targetStatus = zone.dataset.dropZone;
    const currentStatus = draggedTask.dataset.status;
    const shouldToggle =
      (targetStatus === "done" && currentStatus !== "done") ||
      (targetStatus === "pending" && currentStatus === "done");
    if (!shouldToggle) return;
    draggedTask.classList.add("is-completing");
    await fetch(draggedTask.dataset.toggleUrl, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "",
    });
    showToast("Task updated", "success");
    window.location.reload();
  });
});

document.querySelectorAll('form[action*="/tasks/toggle"]').forEach((form) => {
  form.addEventListener("submit", () => {
    const card = form.closest("[data-task-card]");
    card?.classList.add("is-completing");
  });
});

const analyticsFilters = document.querySelectorAll("[data-analytics-filter]");
if (analyticsFilters.length) {
  const applyAnalyticsFilter = (value) => {
    analyticsFilters.forEach((chip) => chip.classList.toggle("is-active", chip.dataset.analyticsFilter === value));
    document.querySelectorAll("[data-analytics-panel]").forEach((panel) => {
      const tokens = (panel.dataset.analyticsPanel || "all").split(/\s+/);
      panel.classList.toggle("is-hidden", value !== "all" && !tokens.includes(value));
    });
  };
  analyticsFilters.forEach((chip) => chip.addEventListener("click", () => applyAnalyticsFilter(chip.dataset.analyticsFilter)));
  applyAnalyticsFilter(document.querySelector("[data-analytics-filter].is-active")?.dataset.analyticsFilter || "all");
}

const playCompletionTone = () => {
  try {
    const AudioContextImpl = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextImpl) return;
    const context = new AudioContextImpl();
    const oscillator = context.createOscillator();
    const gainNode = context.createGain();
    oscillator.type = "sine";
    oscillator.frequency.setValueAtTime(880, context.currentTime);
    oscillator.connect(gainNode);
    gainNode.connect(context.destination);
    gainNode.gain.setValueAtTime(0.0001, context.currentTime);
    gainNode.gain.exponentialRampToValueAtTime(0.16, context.currentTime + 0.02);
    gainNode.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + 0.45);
    oscillator.start();
    oscillator.stop(context.currentTime + 0.45);
  } catch (_error) {
  }
};

const pomodoroRoot = document.querySelector("[data-pomodoro]");
if (pomodoroRoot) {
  const display = pomodoroRoot.querySelector("[data-pomodoro-time]");
  const ring = pomodoroRoot.querySelector("[data-pomodoro-ring]");
  const startBtn = pomodoroRoot.querySelector("[data-pomodoro-start]");
  const pauseBtn = pomodoroRoot.querySelector("[data-pomodoro-pause]");
  const resetBtn = pomodoroRoot.querySelector("[data-pomodoro-reset]");
  const modeBadge = pomodoroRoot.querySelector("[data-pomodoro-mode]");
  const status = pomodoroRoot.querySelector("[data-pomodoro-status]");
  const sessions = { focus: 25 * 60, break: 5 * 60 };
  const circumference = 2 * Math.PI * 52;
  let mode = "focus";
  let remaining = sessions.focus;
  let timer = null;

  const updateRing = () => {
    const total = sessions[mode];
    const progress = remaining / total;
    const offset = circumference * (1 - progress);
    if (ring) ring.style.strokeDashoffset = `${offset}`;
  };

  const render = () => {
    const minutes = String(Math.floor(remaining / 60)).padStart(2, "0");
    const seconds = String(remaining % 60).padStart(2, "0");
    display.textContent = `${minutes}:${seconds}`;
    if (modeBadge) modeBadge.textContent = mode === "focus" ? "Focus" : "Break";
    if (status) status.textContent = mode === "focus" ? "25 min focus session" : "5 min recharge break";
    updateRing();
  };

  const switchMode = () => {
    mode = mode === "focus" ? "break" : "focus";
    remaining = sessions[mode];
    playCompletionTone();
    showToast(mode === "break" ? "Focus session complete. Break started." : "Break complete. Back to focus.", "success");
    render();
  };

  startBtn.addEventListener("click", () => {
    if (timer) return;
    timer = window.setInterval(() => {
      if (remaining > 0) {
        remaining -= 1;
        render();
      } else {
        switchMode();
      }
    }, 1000);
  });

  pauseBtn.addEventListener("click", () => {
    window.clearInterval(timer);
    timer = null;
    showToast("Pomodoro paused", "info");
  });

  resetBtn.addEventListener("click", () => {
    window.clearInterval(timer);
    timer = null;
    mode = "focus";
    remaining = sessions.focus;
    render();
  });

  render();
}

const createChartTools = () => {
  const chartPalette = [
    getCssVar("--primary"),
    getCssVar("--accent"),
    getCssVar("--info"),
    getCssVar("--success"),
    getCssVar("--warning"),
    getCssVar("--danger"),
    getCssVar("--accent-bright"),
    getCssVar("--tone-violet"),
    getCssVar("--tone-cobalt"),
    getCssVar("--tone-aqua"),
    getCssVar("--tone-jade"),
    getCssVar("--tone-peach"),
    getCssVar("--tone-rose"),
    getCssVar("--tone-orchid"),
  ];
  const chartTextColor = getCssVar("--text");
  const chartGridColor = getCssVar("--border");
  const panelColor = getCssVar("--card");
  const mutedColor = getCssVar("--muted");

  const drawEmptyState = (ctx, width, height, message) => {
    ctx.fillStyle = mutedColor;
    ctx.font = "14px Aptos, Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(message, width / 2, height / 2);
    ctx.textAlign = "left";
  };

  const setupCanvas = (canvas) => {
    if (!canvas) return null;
    const ratio = window.devicePixelRatio || 1;
    const width = Math.max(canvas.clientWidth || 320, 320);
    const height = Math.max(canvas.clientHeight || 220, 220);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    return { ctx, width, height };
  };

  const drawLegend = (ctx, labels, colors, width, y) => {
    ctx.font = "12px Aptos, Segoe UI, sans-serif";
    ctx.fillStyle = chartTextColor;
    let x = 12;
    labels.forEach((label, index) => {
      const text = String(label);
      ctx.fillStyle = colors[index % colors.length];
      ctx.fillRect(x, y - 8, 10, 10);
      x += 16;
      ctx.fillStyle = chartTextColor;
      ctx.fillText(text, x, y);
      x += ctx.measureText(text).width + 18;
      if (x > width - 90) {
        x = 12;
        y += 16;
      }
    });
  };

  const drawAxes = (ctx, width, height, maxValue) => {
    const left = 38;
    const right = width - 14;
    const top = 16;
    const bottom = height - 28;
    ctx.strokeStyle = chartGridColor;
    ctx.lineWidth = 1;
    for (let index = 0; index <= 4; index += 1) {
      const y = top + ((bottom - top) / 4) * index;
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(right, y);
      ctx.stroke();
      const value = Math.round(maxValue - (maxValue / 4) * index);
      ctx.fillStyle = chartTextColor;
      ctx.font = "12px Aptos, Segoe UI, sans-serif";
      ctx.fillText(String(value), 6, y + 4);
    }
    return { left, right, top, bottom };
  };

  const drawLineChart = (canvasId, labels, values, color) => {
    const canvas = document.getElementById(canvasId);
    const setup = setupCanvas(canvas);
    if (!setup || !labels.length) return;
    const { ctx, width, height } = setup;
    if (!values.some((value) => value > 0)) {
      drawEmptyState(ctx, width, height, "No completion data yet");
      return;
    }
    const maxValue = Math.max(...values, 1);
    const frame = drawAxes(ctx, width, height, maxValue);
    const step = labels.length > 1 ? (frame.right - frame.left) / (labels.length - 1) : 0;
    const points = values.map((value, index) => ({
      x: frame.left + step * index,
      y: frame.bottom - (value / maxValue) * (frame.bottom - frame.top),
    }));

    ctx.beginPath();
    points.forEach((point, index) => {
      if (index === 0) {
        ctx.moveTo(point.x, point.y);
      } else {
        const previous = points[index - 1];
        const controlX = (previous.x + point.x) / 2;
        ctx.bezierCurveTo(controlX, previous.y, controlX, point.y, point.x, point.y);
      }
    });
    ctx.lineWidth = 3;
    ctx.strokeStyle = color;
    ctx.stroke();

    ctx.lineTo(frame.right, frame.bottom);
    ctx.lineTo(frame.left, frame.bottom);
    ctx.closePath();
    ctx.fillStyle = `${color}22`;
    ctx.fill();

    points.forEach((point) => {
      ctx.beginPath();
      ctx.arc(point.x, point.y, 4, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
    });

    ctx.fillStyle = chartTextColor;
    ctx.font = "12px Aptos, Segoe UI, sans-serif";
    ctx.textAlign = "center";
    labels.forEach((label, index) => {
      ctx.fillText(String(label), frame.left + step * index, height - 8);
    });
    ctx.textAlign = "left";
  };

  const drawBarChart = (canvasId, labels, values, colors) => {
    const canvas = document.getElementById(canvasId);
    const setup = setupCanvas(canvas);
    if (!setup || !labels.length) return;
    const { ctx, width, height } = setup;
    if (!values.some((value) => value > 0)) {
      drawEmptyState(ctx, width, height, "No volume data yet");
      return;
    }
    const maxValue = Math.max(...values, 1);
    const frame = drawAxes(ctx, width, height, maxValue);
    const slot = (frame.right - frame.left) / labels.length;
    const barWidth = Math.min(42, slot * 0.56);

    values.forEach((value, index) => {
      const barHeight = (value / maxValue) * (frame.bottom - frame.top);
      const x = frame.left + slot * index + (slot - barWidth) / 2;
      const y = frame.bottom - barHeight;
      ctx.fillStyle = colors[index % colors.length];
      ctx.fillRect(x, y, barWidth, barHeight);
      ctx.fillStyle = chartTextColor;
      ctx.font = "12px Aptos, Segoe UI, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(String(value), x + barWidth / 2, y - 6);
      ctx.fillText(String(labels[index]), x + barWidth / 2, height - 8);
    });
    ctx.textAlign = "left";
  };

  const drawDonutChart = (canvasId, labels, values, colors, centerText = "") => {
    const canvas = document.getElementById(canvasId);
    const setup = setupCanvas(canvas);
    if (!setup) return;
    const { ctx, width, height } = setup;
    if (!values.some((value) => value > 0)) {
      drawEmptyState(ctx, width, height, "No completion split yet");
      return;
    }
    const total = values.reduce((sum, value) => sum + value, 0) || 1;
    const centerX = width / 2;
    const centerY = height / 2 - 10;
    const radius = Math.min(width, height) * 0.26;
    const innerRadius = radius * 0.58;
    let startAngle = -Math.PI / 2;

    values.forEach((value, index) => {
      const angle = (value / total) * Math.PI * 2;
      ctx.beginPath();
      ctx.moveTo(centerX, centerY);
      ctx.arc(centerX, centerY, radius, startAngle, startAngle + angle);
      ctx.closePath();
      ctx.fillStyle = colors[index % colors.length];
      ctx.fill();
      startAngle += angle;
    });

    ctx.beginPath();
    ctx.fillStyle = panelColor;
    ctx.arc(centerX, centerY, innerRadius, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = chartTextColor;
    ctx.font = "bold 24px Aptos, Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(centerText || `${values[0] || 0}`, centerX, centerY + 8);
    ctx.textAlign = "left";
    drawLegend(ctx, labels, colors, width, height - 14);
  };

  return { chartPalette, drawLineChart, drawBarChart, drawDonutChart };
};

const renderCharts = () => {
  const { chartPalette, drawLineChart, drawBarChart, drawDonutChart } = createChartTools();
  const dashboardData = window.ppdDashboardData;

  if (dashboardData) {
    drawLineChart("dashboardTrendChart", dashboardData.trendLabels, dashboardData.trendValues, getCssVar("--primary"));
    drawDonutChart("dashboardCompletionChart", ["Completed", "Pending"], dashboardData.completionValues, [getCssVar("--success"), getCssVar("--primary")], String(dashboardData.completionValues[0] || 0));
    drawBarChart("dashboardWeeklyChart", dashboardData.weeklyLabels, dashboardData.weeklyValues, chartPalette);
  }
};

const scheduleChartRender = () => {
  renderCharts();
  window.requestAnimationFrame(renderCharts);
  window.setTimeout(renderCharts, 120);
};

scheduleChartRender();
window.addEventListener("load", scheduleChartRender);
window.addEventListener("resize", renderCharts);

const refreshMs = Number.parseInt(document.body.dataset.liveRefresh || "", 10);
if (!Number.isNaN(refreshMs) && refreshMs > 0) {
  window.setInterval(() => {
    if (document.hidden) return;
    if (!notificationPanel?.hidden) return;
    const active = document.activeElement;
    if (active && ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName)) return;
    window.location.reload();
  }, refreshMs);
}
