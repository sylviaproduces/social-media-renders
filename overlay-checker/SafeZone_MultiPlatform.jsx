/*
    Safe Zone Check - Multi-Platform  v1.0
    Vertical safe-zone overlay + automated pre-render check for After Effects (2024+).

    Install (Mac):
      Dockable panel : copy to /Applications/Adobe After Effects 2025/Scripts/ScriptUI Panels/
                       then Window > SafeZone_MultiPlatform.jsx
      One-off run    : File > Scripts > Run Script File...
      Also enable    : Settings > Scripting & Expressions > "Allow Scripts to Write Files and Access Network"

    Zones are defined on a 1080x1920 frame and scale to any 9:16 comp (e.g. 2160x3840).
    BLOCKED = platform UI covers this on organic posts (from your guide PNGs).
    CAUTION = covered on ads, long captions, or per the platform's published ad safe zone.

    Layer name tags:  #skip  -> never check this layer
                      #check -> always check this layer (even full-frame / precomp as one box)
*/
#targetengine "SafeZoneCheck_MULTI"

(function SafeZoneCheck(thisObj) {

    var SCRIPT_NAME = "Safe Zone Check - Multi-Platform";
    var VERSION = "1.0";
    var MULTI = true;
    var MODE_PLATFORMS = ["youtube", "tiktok", "instagram"];
    var ORDER = ["youtube", "tiktok", "instagram"];
    var PLATFORMS = {
        "youtube": {
            "label": "YouTube Shorts",
            "short": "YT",
            "zones": [
                {
                    "name": "Top bar (search / header)",
                    "level": "blocked",
                    "r": [
                        0,
                        0,
                        1080,
                        240
                    ]
                },
                {
                    "name": "Bottom (title, channel, subscribe)",
                    "level": "blocked",
                    "r": [
                        0,
                        1540,
                        1080,
                        1920
                    ]
                },
                {
                    "name": "Left edge",
                    "level": "blocked",
                    "r": [
                        0,
                        0,
                        60,
                        1920
                    ]
                },
                {
                    "name": "Right edge",
                    "level": "blocked",
                    "r": [
                        960,
                        0,
                        1080,
                        1920
                    ]
                },
                {
                    "name": "Button rail (like/dislike/comment/share)",
                    "level": "blocked",
                    "r": [
                        880,
                        720,
                        960,
                        1920
                    ]
                },
                {
                    "name": "Top - Google ad safe zone (288px)",
                    "level": "caution",
                    "r": [
                        0,
                        0,
                        1080,
                        288
                    ]
                },
                {
                    "name": "Bottom - Google ad safe zone (672px)",
                    "level": "caution",
                    "r": [
                        0,
                        1248,
                        1080,
                        1920
                    ]
                },
                {
                    "name": "Right - Google ad safe zone (192px)",
                    "level": "caution",
                    "r": [
                        888,
                        0,
                        1080,
                        1920
                    ]
                }
            ]
        },
        "tiktok": {
            "label": "TikTok",
            "short": "TT",
            "zones": [
                {
                    "name": "Top bar (Following / For You / search)",
                    "level": "blocked",
                    "r": [
                        0,
                        0,
                        1080,
                        160
                    ]
                },
                {
                    "name": "Bottom (username, caption, sound)",
                    "level": "blocked",
                    "r": [
                        0,
                        1440,
                        1080,
                        1920
                    ]
                },
                {
                    "name": "Left edge",
                    "level": "blocked",
                    "r": [
                        0,
                        0,
                        120,
                        1920
                    ]
                },
                {
                    "name": "Right edge",
                    "level": "blocked",
                    "r": [
                        960,
                        0,
                        1080,
                        1920
                    ]
                },
                {
                    "name": "Button rail (profile/like/comment/save/share)",
                    "level": "blocked",
                    "r": [
                        780,
                        840,
                        960,
                        1920
                    ]
                },
                {
                    "name": "Top - TikTok In-Feed template (240px)",
                    "level": "caution",
                    "r": [
                        0,
                        0,
                        1080,
                        240
                    ]
                },
                {
                    "name": "Bottom - long captions / ad CTA (660px)",
                    "level": "caution",
                    "r": [
                        0,
                        1260,
                        1080,
                        1920
                    ]
                }
            ]
        },
        "instagram": {
            "label": "Instagram Reels",
            "short": "IG",
            "zones": [
                {
                    "name": "Top bar (Reels header / camera)",
                    "level": "blocked",
                    "r": [
                        0,
                        0,
                        1080,
                        250
                    ]
                },
                {
                    "name": "Bottom (username, caption, audio)",
                    "level": "blocked",
                    "r": [
                        0,
                        1600,
                        1080,
                        1920
                    ]
                },
                {
                    "name": "Left edge",
                    "level": "blocked",
                    "r": [
                        0,
                        0,
                        120,
                        1920
                    ]
                },
                {
                    "name": "Right edge",
                    "level": "blocked",
                    "r": [
                        960,
                        0,
                        1080,
                        1920
                    ]
                },
                {
                    "name": "Button rail (like/comment/share/save)",
                    "level": "blocked",
                    "r": [
                        845,
                        1152,
                        960,
                        1920
                    ]
                },
                {
                    "name": "Top - Meta 14% (269px)",
                    "level": "caution",
                    "r": [
                        0,
                        0,
                        1080,
                        269
                    ]
                },
                {
                    "name": "Bottom - Meta 35% (672px)",
                    "level": "caution",
                    "r": [
                        0,
                        1248,
                        1080,
                        1920
                    ]
                },
                {
                    "name": "Rail - Meta 40% bottom-right",
                    "level": "caution",
                    "r": [
                        853,
                        1152,
                        1080,
                        1920
                    ]
                }
            ]
        }
    };

    var BASE_W = 1080, BASE_H = 1920;
    var GUIDE_PREFIX = "SAFE ZONE GUIDE";
    var PROBE_NAME = "__safezone_probe__";
    var MARKER_TAG = "SAFEZONE";
    var COLORS = { blocked: [0.92, 0.20, 0.18, 1], caution: [1.0, 0.85, 0.0, 1] };
    var OPACITY = { blocked: 45, caution: 30 };
    var BACKGROUND_COVERAGE = 0.9;   // media covering >=90% of the frame is treated as background
    var MAX_DEPTH = 4;

    // ------------------------------------------------------------------ PURE-BEGIN
    function scaleZones(platformKeys, w, h, includeCaution) {
        var sx = w / BASE_W, sy = h / BASE_H, out = [], i, j, p, z;
        for (i = 0; i < platformKeys.length; i++) {
            p = PLATFORMS[platformKeys[i]];
            for (j = 0; j < p.zones.length; j++) {
                z = p.zones[j];
                if (z.level === "caution" && !includeCaution) { continue; }
                out.push({
                    platform: platformKeys[i], platformLabel: p.label, name: z.name, level: z.level,
                    x1: z.r[0] * sx, y1: z.r[1] * sy, x2: z.r[2] * sx, y2: z.r[3] * sy
                });
            }
        }
        return out;
    }

    function overlaps(b, z, tol) {
        return b.x1 < z.x2 - tol && b.x2 > z.x1 + tol && b.y1 < z.y2 - tol && b.y2 > z.y1 + tol;
    }

    // Returns zones hit by box b. Caution hits are dropped for a platform that already has a blocked hit.
    function zoneHits(b, zones, tol) {
        var hits = [], blockedPlat = {}, i, z;
        for (i = 0; i < zones.length; i++) {
            z = zones[i];
            if (z.level === "blocked" && overlaps(b, z, tol)) { hits.push(z); blockedPlat[z.platform] = true; }
        }
        for (i = 0; i < zones.length; i++) {
            z = zones[i];
            if (z.level === "caution" && !blockedPlat[z.platform] && overlaps(b, z, tol)) { hits.push(z); }
        }
        return hits;
    }

    // Merges per-sample hits into time ranges. tracker: {key: range}, done: [] of finished ranges.
    function trackHit(tracker, done, key, info, t, step) {
        var r = tracker[key];
        if (r && t - r.end <= step * 1.5) { r.end = t; return; }
        if (r) { done.push(r); }
        tracker[key] = { key: key, start: t, end: t, info: info };
    }

    function flushTracker(tracker, done) {
        var k;
        for (k in tracker) { if (tracker.hasOwnProperty(k)) { done.push(tracker[k]); } }
    }

    // a minus b -> up to 4 rects (used so CAUTION shading never stacks on BLOCKED shading)
    function subtractRect(a, b) {
        if (!(a.x1 < b.x2 && a.x2 > b.x1 && a.y1 < b.y2 && a.y2 > b.y1)) { return [a]; }
        var out = [], my1 = Math.max(a.y1, b.y1), my2 = Math.min(a.y2, b.y2);
        if (b.y1 > a.y1) { out.push({ x1: a.x1, y1: a.y1, x2: a.x2, y2: b.y1 }); }
        if (b.y2 < a.y2) { out.push({ x1: a.x1, y1: b.y2, x2: a.x2, y2: a.y2 }); }
        if (b.x1 > a.x1) { out.push({ x1: a.x1, y1: my1, x2: b.x1, y2: my2 }); }
        if (b.x2 < a.x2) { out.push({ x1: b.x2, y1: my1, x2: a.x2, y2: my2 }); }
        return out;
    }

    function subtractAll(rects, cutters) {
        var cur = rects, next, i, j, k, parts;
        for (i = 0; i < cutters.length; i++) {
            next = [];
            for (j = 0; j < cur.length; j++) {
                parts = subtractRect(cur[j], cutters[i]);
                for (k = 0; k < parts.length; k++) {
                    if (parts[k].x2 - parts[k].x1 > 0.5 && parts[k].y2 - parts[k].y1 > 0.5) { next.push(parts[k]); }
                }
            }
            cur = next;
        }
        return cur;
    }

    function guideRects(zones) {
        var blocked = [], caution = [], i;
        for (i = 0; i < zones.length; i++) { (zones[i].level === "blocked" ? blocked : caution).push(zones[i]); }
        return { blocked: blocked, caution: subtractAll(caution, blocked) };
    }
    // ------------------------------------------------------------------ PURE-END

    // ------------------------------------------------------------------ helpers
    function activeComp() {
        var c = app.project ? app.project.activeItem : null;
        return (c && c instanceof CompItem) ? c : null;
    }

    function isVertical(comp) {
        return Math.abs((comp.width * comp.pixelAspect) / comp.height - 0.5625) < 0.01;
    }

    function arrHas(arr, v) {
        for (var i = 0; i < arr.length; i++) { if (arr[i] === v) { return true; } }
        return false;
    }

    function tc(t, comp) {
        try { return timeToCurrentFormat(t, comp.frameRate); } catch (e) { return t.toFixed(2) + "s"; }
    }

    function sourceTimeOf(layer, t) {
        if (layer.timeRemapEnabled) { return layer.property("ADBE Time Remapping").valueAtTime(t, false); }
        return (t - layer.startTime) * 100 / layer.stretch;
    }

    // times[i] = time in chain[i]'s own comp, for outer time t
    function chainTimes(chain, t) {
        var times = [t], i;
        for (i = 1; i < chain.length; i++) { times.push(sourceTimeOf(chain[i - 1], times[i - 1])); }
        return times;
    }

    function visibleAt(chain, t) {
        var times = chainTimes(chain, t), i, op;
        for (i = 0; i < chain.length; i++) {
            if (!chain[i].activeAtTime(times[i])) { return false; }
            op = chain[i].property("ADBE Transform Group").property("ADBE Opacity").valueAtTime(times[i], false);
            if (op < 0.5) { return false; }
        }
        return true;
    }

    function chainName(chain) {
        var n = [], i;
        for (i = 0; i < chain.length; i++) { n.push(chain[i].name); }
        return n.join(" > ");
    }

    // ------------------------------------------------------------------ overlay
    function findGuides(comp) {
        var res = [], i;
        for (i = 1; i <= comp.numLayers; i++) {
            if (comp.layer(i).name.indexOf(GUIDE_PREFIX) === 0) { res.push(comp.layer(i)); }
        }
        return res;
    }

    function removeGuides(comp) {
        var g = findGuides(comp), i;
        for (i = 0; i < g.length; i++) { g[i].locked = false; g[i].remove(); }
        return g.length;
    }

    function addZoneGroup(lyr, groupName, rects, level, comp) {
        if (!rects.length) { return; }
        var root = lyr.property("ADBE Root Vectors Group");
        var grp = root.addProperty("ADBE Vector Group");
        var gi = grp.propertyIndex, i, z, rect, fill;
        grp.name = groupName;
        for (i = 0; i < rects.length; i++) {
            z = rects[i];
            rect = lyr.property("ADBE Root Vectors Group").property(gi).property("ADBE Vectors Group")
                .addProperty("ADBE Vector Shape - Rect");
            rect.property("ADBE Vector Rect Size").setValue([z.x2 - z.x1, z.y2 - z.y1]);
            rect.property("ADBE Vector Rect Position").setValue([
                (z.x1 + z.x2) / 2 - comp.width / 2, (z.y1 + z.y2) / 2 - comp.height / 2]);
        }
        fill = lyr.property("ADBE Root Vectors Group").property(gi).property("ADBE Vectors Group")
            .addProperty("ADBE Vector Graphic - Fill");
        fill.property("ADBE Vector Fill Color").setValue(COLORS[level]);
        fill.property("ADBE Vector Fill Opacity").setValue(OPACITY[level]);
    }

    function buildGuide(comp, platformKeys, includeCaution) {
        var rects = guideRects(scaleZones(platformKeys, comp.width, comp.height, includeCaution));
        var shorts = [], i, lyr, tr;
        for (i = 0; i < platformKeys.length; i++) { shorts.push(PLATFORMS[platformKeys[i]].short); }
        lyr = comp.layers.addShape();
        lyr.name = GUIDE_PREFIX + " - " + shorts.join(" + ");
        tr = lyr.property("ADBE Transform Group");
        tr.property("ADBE Anchor Point").setValue([0, 0]);
        tr.property("ADBE Position").setValue([comp.width / 2, comp.height / 2]);
        // first group added sits on top, so BLOCKED reads above CAUTION
        addZoneGroup(lyr, "BLOCKED - UI covers", rects.blocked, "blocked", comp);
        if (includeCaution) { addZoneGroup(lyr, "CAUTION - ads / long captions", rects.caution, "caution", comp); }
        lyr.guideLayer = true;          // never renders
        lyr.label = 1;
        lyr.startTime = 0;
        lyr.inPoint = 0;
        lyr.outPoint = comp.duration;
        lyr.moveToBeginning();
        lyr.locked = true;
        return lyr;
    }

    // ------------------------------------------------------------------ probe (measures on-screen bounds via expressions)
    function buildExpr(path, ext, wantMax) {
        var s = "var t0 = time;\nvar P0 = thisComp.layer(" + path[0] + ");\n", i;
        for (i = 1; i < path.length; i++) {
            s += "var t" + i + " = P" + (i - 1) + ".sourceTime(t" + (i - 1) + ");\n";
            s += "var P" + i + " = P" + (i - 1) + ".source.layer(" + path[i] + ");\n";
        }
        var L = "P" + (path.length - 1), tl = "t" + (path.length - 1);
        s += "var r = " + L + ".sourceRectAtTime(" + tl + ", " + (ext ? "true" : "false") + ");\n";
        s += "function m(x, y) {\n  var p = " + L + ".toComp([x, y], " + tl + ");\n";
        for (i = path.length - 2; i >= 0; i--) { s += "  p = P" + i + ".toComp([p[0], p[1]], t" + i + ");\n"; }
        s += "  return p;\n}\n";
        s += "var a = m(r.left, r.top), b = m(r.left + r.width, r.top), " +
             "c = m(r.left, r.top + r.height), d = m(r.left + r.width, r.top + r.height);\n";
        var f = wantMax ? "Math.max" : "Math.min";
        s += "[" + f + "(a[0], b[0], c[0], d[0]), " + f + "(a[1], b[1], c[1], d[1])]";
        return s;
    }

    function Probe(comp) {
        var n = comp.layers.addNull(), fx;
        n.name = PROBE_NAME;
        n.property("ADBE Effect Parade").addProperty("ADBE Point Control").name = "sz_min";
        n.property("ADBE Effect Parade").addProperty("ADBE Point Control").name = "sz_max";
        this.layer = n;
    }
    Probe.prototype.target = function (chain, ext) {
        var path = [], i, fx;
        for (i = 0; i < chain.length; i++) { path.push(chain[i].index); }
        fx = this.layer.property("ADBE Effect Parade");
        this.pMin = fx.property("sz_min").property(1);
        this.pMax = fx.property("sz_max").property(1);
        this.pMin.expression = buildExpr(path, ext, false);
        this.pMax.expression = buildExpr(path, ext, true);
    };
    Probe.prototype.bounds = function (t) {
        var a = this.pMin.valueAtTime(t, false), b = this.pMax.valueAtTime(t, false);
        if (this.pMin.expressionError || this.pMax.expressionError) {
            throw new Error(this.pMin.expressionError || this.pMax.expressionError);
        }
        return { x1: a[0], y1: a[1], x2: b[0], y2: b[1] };
    };
    Probe.prototype.remove = function () {
        try { this.layer.remove(); } catch (e) {}
    };

    // ------------------------------------------------------------------ target collection
    function collectTargets(comp, parentChain, depth, recurse, out) {
        var i, L, chain, isPre, force;
        for (i = 1; i <= comp.numLayers; i++) {
            L = comp.layer(i);
            if (L.name === PROBE_NAME || L.name.indexOf(GUIDE_PREFIX) === 0) { continue; }
            if (!(L instanceof AVLayer)) { continue; }                     // cameras, lights
            if (!L.enabled || L.guideLayer || L.adjustmentLayer || L.nullLayer || !L.hasVideo) { continue; }
            try { if (L.isTrackMatte) { continue; } } catch (e1) {}
            if (/#skip/i.test(L.name)) { continue; }
            force = /#check/i.test(L.name);
            chain = parentChain.concat([L]);
            isPre = (L.source !== null && L.source instanceof CompItem);
            if (isPre && recurse && !force && depth < MAX_DEPTH) {
                collectTargets(L.source, chain, depth + 1, recurse, out);
            } else {
                out.push({
                    chain: chain, force: force,
                    kind: (L instanceof TextLayer) ? "text" : (L instanceof ShapeLayer) ? "shape" : isPre ? "precomp" : "media"
                });
            }
        }
    }

    // ------------------------------------------------------------------ the check
    function runCheck(comp, platformKeys, opts) {
        var t0 = new Date().getTime();
        var zones = scaleZones(platformKeys, comp.width, comp.height, opts.caution);
        var tol = comp.width / BASE_W;
        var fd = comp.frameDuration;
        var step = fd * opts.every;
        var start = opts.wholeComp ? 0 : comp.workAreaStart;
        var end = opts.wholeComp ? comp.duration : comp.workAreaStart + comp.workAreaDuration;
        var frameArea = comp.width * comp.height;
        var targets = [], results = [], notes = [], checked = 0, background = 0;
        var probe = null, ti, tg, tracker, done, t, b, hits, h, first, isBg, k;

        collectTargets(comp, [], 0, opts.recurse, targets);

        app.beginSuppressDialogs();
        try {
            probe = new Probe(comp);
            for (ti = 0; ti < targets.length; ti++) {
                tg = targets[ti];
                tracker = {}; done = []; first = true; isBg = false;
                try {
                    probe.target(tg.chain, tg.kind === "shape");
                    for (t = start; t < end - fd * 0.5; t += step) {
                        if (!visibleAt(tg.chain, t)) { continue; }
                        b = probe.bounds(t);
                        if (b.x2 - b.x1 < 1 || b.y2 - b.y1 < 1) { continue; }
                        if (first) {
                            first = false;
                            if (!tg.force && tg.kind !== "text") {
                                var cw = Math.min(b.x2, comp.width) - Math.max(b.x1, 0);
                                var ch = Math.min(b.y2, comp.height) - Math.max(b.y1, 0);
                                if (cw > 0 && ch > 0 && (cw * ch) / frameArea >= BACKGROUND_COVERAGE) { isBg = true; break; }
                            }
                        }
                        hits = zoneHits(b, zones, tol);
                        for (h = 0; h < hits.length; h++) {
                            trackHit(tracker, done, hits[h].platform + "|" + hits[h].name, hits[h], t, step);
                        }
                    }
                } catch (err) {
                    notes.push(chainName(tg.chain) + ": could not measure (" + err.message + ")");
                    continue;
                }
                if (isBg) { background++; continue; }
                checked++;
                flushTracker(tracker, done);
                for (k = 0; k < done.length; k++) {
                    results.push({
                        level: done[k].info.level, platformLabel: done[k].info.platformLabel,
                        platformShort: PLATFORMS[done[k].info.platform].short,
                        zone: done[k].info.name, chain: tg.chain, path: chainName(tg.chain),
                        start: done[k].start, end: done[k].end + fd
                    });
                }
            }
        } finally {
            if (probe) { probe.remove(); }
            app.endSuppressDialogs(false);
        }

        results.sort(function (a, c) {
            if (a.level !== c.level) { return a.level === "blocked" ? -1 : 1; }
            return a.start - c.start;
        });
        return {
            results: results, notes: notes, checked: checked, background: background,
            seconds: (new Date().getTime() - t0) / 1000
        };
    }

    // ------------------------------------------------------------------ markers
    function forEachLayerDeep(comp, fn, visited) {
        var i, L;
        if (arrHas(visited, comp.id)) { return; }
        visited.push(comp.id);
        for (i = 1; i <= comp.numLayers; i++) {
            L = comp.layer(i);
            fn(L);
            if (L instanceof AVLayer && L.source !== null && L.source instanceof CompItem) {
                forEachLayerDeep(L.source, fn, visited);
            }
        }
    }

    function clearMarkers(comp) {
        var removed = 0;
        forEachLayerDeep(comp, function (L) {
            var m = L.property("ADBE Marker"), k;
            if (!m) { return; }
            for (k = m.numKeys; k >= 1; k--) {
                if (String(m.keyValue(k).comment).indexOf(MARKER_TAG) === 0) { m.removeKey(k); removed++; }
            }
        }, []);
        return removed;
    }

    function addMarkers(comp, results) {
        var i, r, L, times, mv, tEnd;
        for (i = 0; i < results.length; i++) {
            r = results[i];
            L = r.chain[r.chain.length - 1];
            times = chainTimes(r.chain, r.start);
            tEnd = chainTimes(r.chain, r.end);
            mv = new MarkerValue(MARKER_TAG + " | " + r.level.toUpperCase() + " | " + r.platformShort + " | " + r.zone);
            mv.duration = Math.max(0, tEnd[tEnd.length - 1] - times[times.length - 1]);
            try { mv.label = (r.level === "blocked") ? 1 : 2; } catch (e) {}
            L.property("ADBE Marker").setValueAtTime(times[times.length - 1], mv);
        }
    }

    // ------------------------------------------------------------------ UI
    function buildUI(thisObj) {
        var win = (thisObj instanceof Panel) ? thisObj
            : new Window("palette", SCRIPT_NAME, undefined, { resizeable: true });
        var lastResults = [], lastComp = null, i;
        var platformBoxes = {};

        win.orientation = "column";
        win.alignChildren = ["fill", "top"];
        win.spacing = 6;
        win.margins = 10;

        if (MULTI) {
            var pp = win.add("panel", undefined, "Platforms");
            pp.orientation = "row";
            pp.alignChildren = ["left", "center"];
            for (i = 0; i < ORDER.length; i++) {
                platformBoxes[ORDER[i]] = pp.add("checkbox", undefined, PLATFORMS[ORDER[i]].label);
                platformBoxes[ORDER[i]].value = true;
            }
        } else {
            win.add("statictext", undefined, "Platform: " + PLATFORMS[MODE_PLATFORMS[0]].label);
        }

        var op = win.add("panel", undefined, "Options");
        op.orientation = "column";
        op.alignChildren = ["left", "top"];
        var cbCaution = op.add("checkbox", undefined, "Include CAUTION zones (ads / long captions)");
        cbCaution.value = true;
        var cbRecurse = op.add("checkbox", undefined, "Look inside precomps");
        cbRecurse.value = true;
        var cbMarkers = op.add("checkbox", undefined, "Add markers on problem layers");
        cbMarkers.value = true;
        var g1 = op.add("group");
        g1.add("statictext", undefined, "Sample every:");
        var ddEvery = g1.add("dropdownlist", undefined, ["1 frame", "2 frames", "3 frames", "5 frames", "10 frames"]);
        ddEvery.selection = 2;
        g1.add("statictext", undefined, "Range:");
        var ddRange = g1.add("dropdownlist", undefined, ["Work area", "Whole comp"]);
        ddRange.selection = 0;

        var b1 = win.add("group");
        b1.alignChildren = ["fill", "center"];
        var btnOverlay = b1.add("button", undefined, "Toggle Overlay");
        var btnCheck = b1.add("button", undefined, "Run Check");
        var btnClear = b1.add("button", undefined, "Clear Markers");

        var list = win.add("listbox", undefined, [], {
            numberOfColumns: 5, showHeaders: true,
            columnTitles: ["Level", "App", "Zone", "Layer", "Time"],
            columnWidths: [70, 40, 190, 170, 160]
        });
        list.preferredSize = [640, 220];
        list.alignment = ["fill", "fill"];

        var status = win.add("statictext", undefined, "Open a 9:16 comp, then Run Check. Double-click a row to jump to it.", { multiline: true });
        status.preferredSize = [640, 40];

        function selectedPlatforms() {
            if (!MULTI) { return MODE_PLATFORMS; }
            var res = [], j;
            for (j = 0; j < ORDER.length; j++) { if (platformBoxes[ORDER[j]].value) { res.push(ORDER[j]); } }
            return res;
        }

        function getOpts() {
            var ev = [1, 2, 3, 5, 10];
            return {
                caution: cbCaution.value, recurse: cbRecurse.value, markers: cbMarkers.value,
                every: ev[ddEvery.selection.index], wholeComp: ddRange.selection.index === 1
            };
        }

        function needComp() {
            var c = activeComp();
            if (!c) { alert("Select or open a composition first."); return null; }
            if (!isVertical(c)) {
                alert(c.name + " is " + c.width + "x" + c.height + ". These guides are for 9:16 vertical comps (e.g. 1080x1920).");
                return null;
            }
            if (selectedPlatforms().length === 0) { alert("Tick at least one platform."); return null; }
            return c;
        }

        function doCheck() {
            var comp = needComp(), res, opts, nB = 0, nC = 0, j, r, it, msg;
            if (!comp) { return null; }
            opts = getOpts();
            status.text = "Checking " + comp.name + " ...";
            app.beginUndoGroup("Safe Zone Check");
            try {
                if (opts.markers) { clearMarkers(comp); }
                res = runCheck(comp, selectedPlatforms(), opts);
                if (opts.markers) { addMarkers(comp, res.results); }
            } catch (e) {
                alert("Safe Zone Check failed:\n" + e.toString() + (e.line ? " (line " + e.line + ")" : ""));
                return null;
            } finally {
                app.endUndoGroup();
            }
            list.removeAll();
            lastResults = res.results;
            lastComp = comp;
            for (j = 0; j < res.results.length; j++) {
                r = res.results[j];
                if (r.level === "blocked") { nB++; } else { nC++; }
                it = list.add("item", r.level.toUpperCase());
                it.subItems[0].text = r.platformShort;
                it.subItems[1].text = r.zone;
                it.subItems[2].text = r.path;
                it.subItems[3].text = tc(r.start, comp) + " - " + tc(r.end, comp);
            }
            if (nB === 0 && nC === 0) {
                msg = "ALL CLEAR - nothing enters the safe zones. Ready to render.";
            } else {
                msg = nB + " BLOCKED, " + nC + " CAUTION.";
            }
            msg += "  (" + res.checked + " layers checked, " + res.background + " background skipped, " + res.seconds.toFixed(1) + "s)";
            if (res.notes.length) { msg += "\n" + res.notes.length + " layer(s) could not be measured: " + res.notes[0]; }
            status.text = msg;
            return { blocked: nB, caution: nC, comp: comp };
        }

        btnOverlay.onClick = function () {
            var comp = needComp();
            if (!comp) { return; }
            app.beginUndoGroup("Toggle Safe Zone Overlay");
            try {
                if (removeGuides(comp) > 0) {
                    status.text = "Overlay removed.";
                } else {
                    buildGuide(comp, selectedPlatforms(), cbCaution.value);
                    status.text = "Overlay added (guide layer - it will not render).";
                }
            } catch (e) {
                alert("Could not toggle overlay:\n" + e.toString());
            } finally {
                app.endUndoGroup();
            }
        };

        btnCheck.onClick = function () { doCheck(); };

        btnClear.onClick = function () {
            var comp = activeComp(), n;
            if (!comp) { alert("Select or open a composition first."); return; }
            app.beginUndoGroup("Clear Safe Zone Markers");
            try { n = clearMarkers(comp); } finally { app.endUndoGroup(); }
            list.removeAll();
            status.text = n + " safe-zone marker(s) removed.";
        };

        list.onDoubleClick = function () {
            if (!list.selection || !lastComp) { return; }
            var r = lastResults[list.selection.index], j;
            try {
                lastComp.openInViewer();
                lastComp.time = r.start;
                for (j = 1; j <= lastComp.numLayers; j++) { lastComp.layer(j).selected = false; }
                r.chain[0].selected = true;
            } catch (e) {}
        };

        win.onResizing = win.onResize = function () { this.layout.resize(); };
        if (win instanceof Window) {
            win.center();
            win.show();
        } else {
            win.layout.layout(true);
        }
        return win;
    }

    buildUI(thisObj);

})(this);
