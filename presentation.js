(function () {
  "use strict";

  var slides = Array.prototype.slice.call(document.querySelectorAll(".slide"));
  var total = slides.length;
  var progress = document.getElementById("progress");
  var dotsNav = document.getElementById("dots");
  var counter = document.getElementById("counter");
  var index = 0;

  // Build navigation dots.
  slides.forEach(function (_, i) {
    var button = document.createElement("button");
    button.type = "button";
    button.setAttribute("aria-label", "Slayd " + (i + 1));
    button.addEventListener("click", function () { go(i); });
    dotsNav.appendChild(button);
  });
  var dots = Array.prototype.slice.call(dotsNav.children);

  function easeOutCubic(t) {
    return 1 - Math.pow(1 - t, 3);
  }

  // Animate a .count element from data-from (default 0) to data-to.
  function animateCount(el) {
    var to = parseFloat(el.dataset.to);
    var from = parseFloat(el.dataset.from || "0");
    var decimals = parseInt(el.dataset.decimals || "0", 10);
    var duration = parseInt(el.dataset.dur || "1100", 10);
    if (isNaN(to)) { return; }
    if (el._raf) { cancelAnimationFrame(el._raf); }
    var start = performance.now();
    function frame(now) {
      var p = Math.min(1, (now - start) / duration);
      var value = from + (to - from) * easeOutCubic(p);
      el.textContent = value.toFixed(decimals);
      if (p < 1) {
        el._raf = requestAnimationFrame(frame);
      }
    }
    el._raf = requestAnimationFrame(frame);
  }

  // Typewriter for the demo terminal slide.
  function runTyping(slide) {
    var body = slide.querySelector(".term-body");
    if (!body) { return; }
    var token = {};
    slide._typeToken = token;
    var lines = JSON.parse(body.dataset.lines || "[]");
    body.textContent = "";
    var lineIndex = 0;
    var charIndex = 0;
    var lineEl = null;

    function step() {
      if (slide._typeToken !== token) { return; }
      if (lineIndex >= lines.length) {
        var cursor = document.createElement("span");
        cursor.className = "term-cursor";
        body.appendChild(cursor);
        return;
      }
      var line = lines[lineIndex];
      if (!lineEl) {
        lineEl = document.createElement("div");
        lineEl.className = "term-line" + (line.cls ? " " + line.cls : "");
        body.appendChild(lineEl);
        body.scrollTop = body.scrollHeight;
      }
      var text = line.text || "";
      if (charIndex < text.length) {
        charIndex += 1;
        lineEl.textContent = text.slice(0, charIndex);
        var delay = line.cls === "cmd" ? 26 : (line.cls === "head" ? 16 : 4);
        setTimeout(step, delay);
      } else {
        lineIndex += 1;
        charIndex = 0;
        lineEl = null;
        setTimeout(step, line.cls === "cmd" ? 420 : 90);
      }
    }
    step();
  }

  function activate(slide) {
    slide.querySelectorAll(".count").forEach(animateCount);
    runTyping(slide);
  }

  function updateChrome() {
    progress.style.width = ((index + 1) / total * 100) + "%";
    dots.forEach(function (dot, i) {
      dot.classList.toggle("on", i === index);
    });
    counter.textContent = String(index + 1).padStart(2, "0") + " / " + String(total).padStart(2, "0");
  }

  function go(next) {
    var target = Math.max(0, Math.min(total - 1, next));
    if (target === index) { return; }
    slides[index].classList.remove("active");
    slides[index].setAttribute("aria-hidden", "true");
    slides[index]._typeToken = null;
    index = target;
    slides[index].classList.add("active");
    slides[index].setAttribute("aria-hidden", "false");
    try { history.replaceState(null, "", "#" + (index + 1)); } catch (err) { /* file:// */ }
    updateChrome();
    activate(slides[index]);
  }

  function readHash() {
    var n = parseInt((location.hash || "").replace("#", ""), 10);
    if (isNaN(n)) { return 0; }
    return Math.max(0, Math.min(total - 1, n - 1));
  }

  document.getElementById("prev").addEventListener("click", function () { go(index - 1); });
  document.getElementById("next").addEventListener("click", function () { go(index + 1); });

  document.addEventListener("keydown", function (event) {
    var key = event.key;
    if (key === "ArrowRight" || key === "ArrowDown" || key === "PageDown" || key === " ") {
      event.preventDefault();
      go(index + 1);
    } else if (key === "ArrowLeft" || key === "ArrowUp" || key === "PageUp") {
      event.preventDefault();
      go(index - 1);
    } else if (key === "Home") {
      event.preventDefault();
      go(0);
    } else if (key === "End") {
      event.preventDefault();
      go(total - 1);
    } else if (key === "f" || key === "F") {
      if (!document.fullscreenElement) {
        if (document.documentElement.requestFullscreen) {
          document.documentElement.requestFullscreen().catch(function () {});
        }
      } else if (document.exitFullscreen) {
        document.exitFullscreen();
      }
    }
  });

  // Touch swipe navigation.
  var touchX = null;
  var touchY = null;
  document.addEventListener("touchstart", function (event) {
    touchX = event.touches[0].clientX;
    touchY = event.touches[0].clientY;
  }, { passive: true });
  document.addEventListener("touchend", function (event) {
    if (touchX === null) { return; }
    var dx = event.changedTouches[0].clientX - touchX;
    var dy = event.changedTouches[0].clientY - touchY;
    if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {
      go(index + (dx < 0 ? 1 : -1));
    }
    touchX = null;
    touchY = null;
  }, { passive: true });

  // Initial state (supports opening a specific slide via #3).
  index = readHash();
  slides.forEach(function (slide, i) {
    slide.setAttribute("aria-hidden", i === index ? "false" : "true");
  });
  slides[index].classList.add("active");
  updateChrome();
  activate(slides[index]);
})();
