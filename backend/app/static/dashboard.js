// Live dashboard: applies the server's "snapshot" and "delta" events to the page.
// Elements are looked up by id at apply time because htmx may have swapped a card.
// Only textContent and dataset are written, never HTML strings.
(function () {
  "use strict";

  function setText(id, text) {
    var el = document.getElementById(id);
    if (el && text !== undefined && text !== null) {
      el.textContent = text;
    }
    return el;
  }

  function lightFlag(on) {
    if (on === null || on === undefined) {
      return "none";
    }
    return on ? "true" : "false";
  }

  function applyDevice(dev) {
    if (!dev) {
      return;
    }
    var badge = setText("dev-badge", dev.badge_text);
    if (badge) {
      badge.dataset.online = dev.online ? "true" : "false";
    }
    setText("dev-age", dev.age_text);
  }

  function applyRoom(room) {
    var card = document.getElementById("room-" + room.id);
    if (!card) {
      return;
    }
    // Another browser changed the mode or the manual switch: this card's forms are stale.
    if (card.dataset.mode !== room.mode || (room.mode === "manual" && card.dataset.manualOn !== String(room.manual_on))) {
      window.location.reload();
      return;
    }
    setText("room-" + room.id + "-mode", room.mode_text);
    var light = setText("room-" + room.id + "-light", room.light_text);
    if (light) {
      light.dataset.on = lightFlag(room.light_on);
    }
    setText("room-" + room.id + "-reason", room.reason_text);
  }

  // Día / Noche badge of the twilight sensor. Inside the hysteresis band the server cannot know
  // the previous label, so the badge keeps the one it already shows.
  function applyDayNight(s) {
    var badge = document.getElementById("sensor-" + s.id + "-daynight");
    var dn = s.day_night;
    if (!badge || !dn) {
      return;
    }
    if (!dn.text) {
      badge.hidden = true;
      badge.textContent = "";
      return;
    }
    if (dn.hold && !badge.hidden && badge.textContent) {
      return;
    }
    badge.textContent = dn.text;
    badge.dataset.label = dn.text;
    badge.hidden = false;
  }

  function apply(data) {
    applyDevice(data.device);
    (data.rooms || []).forEach(applyRoom);
    (data.sensors || []).forEach(function (s) {
      setText("sensor-" + s.id + "-value", s.value_text);
      applyDayNight(s);
    });
  }

  function handler(event) {
    try {
      apply(JSON.parse(event.data));
    } catch (e) {
      // a malformed event is skipped; the next one repairs the view
    }
  }

  var source = new EventSource("/api/stream");
  source.addEventListener("snapshot", handler);
  source.addEventListener("delta", handler);
  source.onerror = function () {
    if (source.readyState === EventSource.CLOSED) {
      // for example a 401 after the session expired: reload so the login redirect applies
      setTimeout(function () {
        window.location.reload();
      }, 3000);
    }
  };
})();
