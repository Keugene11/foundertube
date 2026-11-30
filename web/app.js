(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const main = $("#main"), side = $("#side");
  const PAGE = 48;
  let DB = null, byId = new Map(), shardCache = new Map(), SHARDS = 64;

  // ---------- storage (best effort) ----------
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
  };
  let history = store.get("ft-history", []);   // [{id, at}]
  let saved = new Set(store.get("ft-saved", []));
  let hidden = new Set(store.get("ft-hidden", []));
  // YouTube watch history imported from Google Takeout: ids packed as one string (11 chars each)
  const unpack = s => new Set((s || "").match(/.{11}/g) || []);
  let ytSeen = unpack(store.get("ft-yt", ""));
  let showYt = store.get("ft-yt-show", false);
  let marked = new Set(store.get("ft-marked", []));   // "Seen it" button on cards
  const ok = v => !hidden.has(v.id) && !marked.has(v.id) && (showYt || !ytSeen.has(v.id));
  const seen = () => new Set(history.map(h => h.id));

  // ---------- helpers ----------
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtDur = s => { if (!s) return ""; const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); };
  const fmtN = n => n == null ? "" : n >= 1e9 ? (n / 1e9).toFixed(1).replace(/\.0$/, "") + "B" : n >= 1e6 ? (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M" : n >= 1e3 ? (n / 1e3).toFixed(n >= 1e4 ? 0 : 1).replace(/\.0$/, "") + "K" : String(n);
  const yr = v => v.u ? v.u.slice(0, 4) : new Date(v.f * 1000).getFullYear();
  const ago = t => { const d = (Date.now() / 1000 - t) / 86400; if (d < 1) return "today"; if (d < 30) return Math.floor(d) + "d ago"; if (d < 365) return Math.floor(d / 30) + "mo ago"; const y = Math.floor(d / 365); return y + (y === 1 ? " year ago" : " years ago"); };
  const hue = s => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h % 360; };
  const avatar = (name, cls = "av") => `<div class="${cls}" style="background:hsl(${hue(name || "?")} 55% 45%)">${esc((name || "?").replace(/^@/, "")[0]?.toUpperCase() || "?")}</div>`;
  // the frame from the middle of the video, not the clickbait thumbnail
  const thumb = id => `https://i.ytimg.com/vi/${id}/hq2.jpg`;
  const crc32 = (() => { const T = new Uint32Array(256); for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; T[i] = c >>> 0; } return s => { let c = 0xffffffff; for (let i = 0; i < s.length; i++) c = T[(c ^ s.charCodeAt(i)) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }; })();
  async function hnFor(id) {
    const s = crc32(id) % SHARDS;
    if (!shardCache.has(s)) shardCache.set(s, fetch(`data/hn/${s}.json`).then(r => r.json()).catch(() => ({})));
    return (await shardCache.get(s))[id] || { stories: [], comments: [] };
  }

  const ICON = {
    home: '<path d="M3 11l9-7 9 7v9a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1z"/>',
    you: '<path d="M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.5 6.7 19.4l1.2-6L3.4 9.3l6-.7z"/>',
    fire: '<path d="M12 3s5 4.5 5 10a5 5 0 01-10 0c0-2.5 1.5-4 1.5-4S9 12 11 12c0-4 1-9 1-9z"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    hist: '<path d="M3 12a9 9 0 103-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
    save: '<path d="M6 3h12v18l-6-4-6 4z"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/>',
    dot: '<circle cx="12" cy="12" r="3"/>',
    yt: '<path d="M14 3h7v7M10 14L21 3M19 14v6a1 1 0 01-1 1H4a1 1 0 01-1-1V6a1 1 0 011-1h6"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    shuffle: '<path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/>',
  };
  const ic = n => `<svg viewBox="0 0 24 24">${ICON[n]}</svg>`;

  // ---------- ranking ----------
  // "Top" = HN signal (distinct people recommending + story upvotes), gently favoring videos
  // people still bring up. "For You" reweights by the topics/channels you actually watch.
  function affinity() {
    const tw = {}, cw = {};
    const now = Date.now() / 1000;
    history.slice(-200).forEach(h => {
      const v = byId.get(h.id); if (!v) return;
      const w = Math.exp(-(now - h.at) / (86400 * 14));
      tw[v.k] = (tw[v.k] || 0) + w; cw[v.c] = (cw[v.c] || 0) + w;
    });
    return { tw, cw };
  }
  function forYou() {
    const s = seen(), { tw, cw } = affinity();
    const tsum = Object.values(tw).reduce((a, b) => a + b, 0) || 1;
    const seed = Math.floor(Date.now() / 3.6e6); // reshuffles hourly
    return DB.videos.filter(v => !s.has(v.id) && ok(v)).map(v => {
      const t = (tw[v.k] || 0) / tsum, c = Math.min(cw[v.c] || 0, 3);
      const jitter = ((crc32(v.id + seed) % 1000) / 1000) * 0.9;
      return [Math.log1p(v.s) * (0.6 + 2.2 * t + 0.35 * c) + jitter, v];
    }).sort((a, b) => b[0] - a[0]).map(x => x[1]);
  }
  const SORTS = {
    top: { label: "Top on HN", f: (a, b) => b.s - a.s },
    recent: { label: "Recently shared", f: (a, b) => b.f - a.f },
    views: { label: "Most viewed", f: (a, b) => (b.w || 0) - (a.w || 0) },
    new: { label: "Newest uploads", f: (a, b) => (b.u || "").localeCompare(a.u || "") },
    short: { label: "Under 20 min", filter: v => v.d && v.d < 1200, f: (a, b) => b.s - a.s },
    long: { label: "Deep dives (1h+)", filter: v => v.d && v.d >= 3600, f: (a, b) => b.s - a.s },
  };

  // ---------- views ----------
  function card(v, i) {
    const watched = seen().has(v.id);
    return `<div class="vc" tabindex="-1" data-id="${v.id}" data-i="${i}">
      <div class="thumb"><img loading="lazy" src="${thumb(v.id)}" onerror="this.onerror=null;this.src='https://i.ytimg.com/vi/${v.id}/hqdefault.jpg'" alt="">
        ${v.d ? `<span class="dur">${fmtDur(v.d)}</span>` : ""}${watched || ytSeen.has(v.id) ? '<span class="seen"></span>' : ""}<button class="seenbtn" title="Seen it, hide this">Seen it</button></div>
      <div class="meta">${avatar(v.c)}<div>
        <h3 class="t" title="${esc(v.t)}">${esc(v.t)}</h3>
        <div class="ch">${esc(v.c)}</div>
        <div class="st">${v.x ? `${fmtN(v.w)} views · ${v.y || yr(v)}` : `<span class="hn">▲ ${v.p}</span> on HN${v.w ? " · " + fmtN(v.w) + " views" : ""} · ${yr(v)}`}</div>
      </div></div></div>`;
  }

  let gridState = null;
  function renderGrid({ title, sub = "", list, chips = true, activeTopic = null, sort = null, emptyMsg = "Nothing here yet.", pre = "" }) {
    gridState = { list, shown: 0 };
    const chipHtml = chips ? `<div class="chips">
      <a class="chip ${!activeTopic ? "on" : ""}" href="#/">All</a>
      ${DB.topics.map(([t]) => `<a class="chip ${activeTopic === t ? "on" : ""}" href="#/t/${encodeURIComponent(t)}">${esc(t)}</a>`).join("")}
    </div>` : "";
    const sortHtml = sort ? `<div class="sort">${Object.entries(SORTS).map(([k, s]) =>
      `<a class="chip ${sort.key === k ? "on" : ""}" href="${sort.base}${sort.base.includes("?") ? "&" : "?"}sort=${k}">${s.label}</a>`).join("")}</div>` : "";
    main.innerHTML = `${chipHtml}${pre}<div class="head"><h2>${esc(title)}</h2><span class="sub">${sub}</span>${sortHtml}</div>
      <div class="grid" id="grid"></div>${list.length ? "" : `<div class="empty">${emptyMsg}</div>`}<button class="more" id="more" hidden>Show more</button>`;
    moreCards();
    $("#more").onclick = moreCards;
    selected = -1;
  }
  function moreCards() {
    const g = $("#grid"); if (!g || !gridState) return;
    const { list } = gridState;
    const next = list.slice(gridState.shown, gridState.shown + PAGE);
    g.insertAdjacentHTML("beforeend", next.map((v, j) => card(v, gridState.shown + j)).join(""));
    gridState.shown += next.length;
    $("#more").hidden = gridState.shown >= list.length;
  }
  // infinite scroll
  window.addEventListener("scroll", () => {
    if (!gridState || !$("#grid")) return;
    if (window.innerHeight + window.scrollY > document.body.offsetHeight - 900 && gridState.shown < gridState.list.length) moreCards();
  }, { passive: true });

  function sorted(list, key) {
    const s = SORTS[key] || SORTS.top;
    return (s.filter ? list.filter(s.filter) : list.slice()).sort(s.f);
  }

  function viewHome(params) {
    const key = params.get("sort") || "top";
    const list = sorted(DB.videos.filter(v => !v.x && ok(v)), key);
    renderGrid({ title: "Home", sub: `${list.length.toLocaleString()} videos Hacker News recommended`, list, sort: { key, base: "#/" } });
  }
  function viewTopic(t, params) {
    const key = params.get("sort") || "top";
    const list = sorted(DB.videos.filter(v => v.k === t && ok(v)), key);
    renderGrid({ title: t, sub: `${list.length.toLocaleString()} videos`, list, activeTopic: t, sort: { key, base: `#/t/${encodeURIComponent(t)}` } });
  }
  // ---------- feeds: 10 different recipes over the same index ----------
  const INTERVIEW_RX = /\b(interview|interviews|podcast|conversation|in conversation|fireside|q ?& ?a|ama|chats? with|talks? with|sits down|episode|ep\.? ?\d+|#\d+)\b/i;
  const DOC_RX = /\b(documentary|full documentary|the story of|history of|inside the|rise and fall|untold|origins?|the making of|how .{0,40}(was built|were built|is made|are made|works))\b/i;
  const TALK_RX = /\b(talk|keynote|lecture|conference|conf|summit|tedx?|goto|strange loop|cppcon|pycon|jsconf|def ?con|ccc|\dc3|meetup|seminar|colloquium|symposium|workshop)\b/i;
  const inT = (...ts) => v => ts.includes(v.k);
  const lg = x => Math.log1p(x || 0);
  // the year a video is ABOUT: a year in the title ("Macworld 2007", "(1984)") beats the upload year
  const ERA_RX = /\b(19[3-9]\d|20[0-2]\d)\b/;
  const era = v => { if (v.y) return v.y; const m = v.t.match(ERA_RX); return m ? +m[1] : +(v.u || "").slice(0, 4) || +yr(v); };
  const TM_TOPICS = new Set(["Keynotes & Launches", "Computing History & Retro", "Tech Companies & Business", "Tech Humor & Classics", "Startups & Founders"]);
  const CANDID_RX = /day in the life|behind the scenes|office tour|\btour\b|rare|footage|\bearly\b|\byoung\b|unseen|first interview|at home|documentary|vlog|candid|inside/i;
  // fun feeds: popular + HN-loved, short beats long
  const fun = (v, r) => 0.6 * lg(v.s) + 0.25 * lg(v.w) - (v.d > 3600 ? 1 : 0) + r * 1.5;
  const TALKY_RX = /\b(interview|podcast|conversation|fireside|panel|keynote|lecture|talk|q ?& ?a|ama|episode|#\d+|conference|summit)\b/i;
  const DRAMA_RX = /\b(scandal|fraud|downfall|collapse|rise and fall|fall of|lawsuit|sued|fired|feud|drama|bankrupt\w*|implod\w*|theranos|ftx|enron|wework|shkreli|disaster|failed|failure|death of|killed)\b/i;
  const UNFILT_RX = /day in the life|behind the scenes|\btour\b|rare|footage|\byoung\b|unseen|at home|vlog|candid|inside|reacts?|laugh|funny|weird|awkward|meltdown|\brant\b|prank|first time|\bdemo\b|dance|\bplays?\b/i;
  const WTF_RX = /\b(impossible|bizarre|weird|strange|insane|crazy|unbelievable|world'?s (first|largest|smallest|biggest|fastest|only)|never seen|mystery|secret|strangest|absurd|ridiculous|what happens (if|when))\b/i;
  const HACK_RX = /\b(hack(ed|er|ing)?|heist|scams?|stole|exploit\w*|cheat\w*|jailbreak|pwn\w*|phish\w*|ransom\w*)\b/i;
  const BOOM_RX = /\b(explo\w*|rockets?|launch|crash\w*|blow\w* up|boom|nuclear|fire|destroy\w*|smash\w*|fail\w*|collapse\w*|implo\w*|lightning|meltdown)\b/i;
  const FEEDS = [
    { k: "timemachine", n: "Tech Time Machine", b: "Keynotes, company history, old interviews and classic clips from 2012 and earlier. Deep cuts first, the famous ones you've seen sink.",
      f: v => TM_TOPICS.has(v.k) && era(v) <= 2012, sc: (v, r) => lg(v.s) - 0.25 * lg(v.w ?? 200000) + r * 1.2 },
    { k: "lol", n: "LOL", b: "Tech humor and classics: Retro Encabulator, MongoDB is web scale, Ballmer and friends.", f: v => v.k === "Tech Humor & Classics", sc: fun },
    { k: "drama", n: "Tech Drama & Downfalls", b: "Frauds, feuds, implosions and rise-and-fall stories.", f: v => DRAMA_RX.test(v.t) && !TALKY_RX.test(v.t), sc: fun },
    { k: "unfiltered", n: "Founders Unfiltered", b: "Founders off-script: day in the life, office tours, behind the scenes, weird moments. No sit-down interviews.",
      f: v => v.g && UNFILT_RX.test(v.t) && !TALKY_RX.test(v.t), sc: fun },
    { k: "wtf", n: "Wait, That's Possible?", b: "Bizarre, impossible-sounding, world's-first stuff.", f: v => WTF_RX.test(v.t) && (v.d || 0) < 2400, sc: fun },
    { k: "hacks", n: "Hacks, Heists & Scams", b: "Exploits, cons, cheats and the people who pulled them off.",
      f: v => (v.k === "Security & Hacking" || HACK_RX.test(v.t)) && (v.d || 0) < 3000, sc: fun },
    { k: "builds", n: "Satisfying Builds", b: "Making, machining, restoring and figuring out how things work. Under 30 minutes.",
      f: v => inT("Making & DIY", "Engineering & How Things Work", "Hardware & Electronics")(v) && (v.d || 0) < 1800 && !TALKY_RX.test(v.t), sc: fun },
    { k: "boom", n: "Things That Go Boom", b: "Rockets, explosions, crashes and spectacular failures.", f: v => BOOM_RX.test(v.t) && (v.d || 0) < 1800 && !TALKY_RX.test(v.t), sc: fun },
    { k: "games", n: "Game Breakers", b: "Speedruns, glitches, hacks and how games pulled off the impossible.",
      f: v => v.k === "Games & Game Dev" && (v.d || 0) < 2700 && !TALKY_RX.test(v.t), sc: fun },
    { k: "retro", n: "Retro Joyride", b: "Short, fun old tech: commercials, gadgets, launches and oddities. Under 20 minutes.",
      f: v => inT("Computing History & Retro", "Keynotes & Launches", "Tech Humor & Classics")(v) && (v.d || 0) < 1200 && !TALKY_RX.test(v.t), sc: fun },
    { k: "mind", n: "Mind-Benders", b: "Short science and math that rewires your brain. Under 25 minutes.",
      f: v => inT("Math", "Physics", "Space", "Biology & Medicine", "Chemistry & Materials", "Nature & Earth", "Psychology & Mind")(v) && (v.d || 0) < 1500 && !TALKY_RX.test(v.t), sc: fun },
  ];
  // ranked list for a feed: recipe score + hourly jitter, skip watched/hidden, then spread out channels
  function feedList(fd) {
    const s = seen(), seed = Math.floor(Date.now() / 3.6e6);
    const ranked = DB.videos.filter(v => ok(v) && !s.has(v.id) && fd.f(v))
      .map(v => [fd.sc(v, (crc32(v.id + fd.k + seed) % 1000) / 1000), v]).sort((a, b) => b[0] - a[0]).map(x => x[1]);
    const per = {}, head = [], tail = [];
    for (const v of ranked) ((per[v.c] = (per[v.c] || 0) + 1) <= 2 || head.length >= 48 ? head : tail).push(v);
    return head.concat(tail);
  }
  function viewFeed(k) {
    const fd = FEEDS.find(f => f.k === k);
    if (!fd) return viewFeed(FEEDS[0].k);
    const list = feedList(fd);
    renderGrid({ title: fd.n, sub: `${esc(fd.b)} · ${list.length.toLocaleString()} videos`, list, chips: false,
      pre: `<div class="chips">${FEEDS.map((f, i) => `<a class="chip ${f.k === k ? "on" : ""}" href="#/feed/${f.k}">${i + 1}. ${esc(f.n)}</a>`).join("")}</div>` });
  }
  function viewForYou() {
    const n = history.length;
    renderGrid({
      title: "For You", sub: n ? `Tuned on the ${n} video${n === 1 ? "" : "s"} you've opened. Stays in this browser.` : "Open a few videos and this tunes itself to you. No account, nothing leaves your browser.",
      list: forYou(),
    });
  }
  function viewHistory() {
    const list = [...history].reverse().map(h => byId.get(h.id)).filter(Boolean);
    const uniq = [...new Map(list.map(v => [v.id, v])).values()];
    renderGrid({ title: "History", sub: uniq.length ? `<a href="#" id="clearH">Clear history</a>` : "", list: uniq, chips: false, emptyMsg: "Videos you open show up here." });
    const c = $("#clearH"); if (c) c.onclick = e => { e.preventDefault(); history = []; store.set("ft-history", history); route(); };
  }
  function viewSaved() {
    const list = [...saved].reverse().map(id => byId.get(id)).filter(Boolean);
    renderGrid({ title: "Watch later", list, chips: false, emptyMsg: "Hit Save on any video to keep it here." });
  }
  function viewChannel(name) {
    const list = DB.videos.filter(v => v.c === name).sort((a, b) => b.s - a.s);
    renderGrid({ title: name, sub: `${list.length} video${list.length === 1 ? "" : "s"} recommended on HN`, list, chips: false });
  }
  function viewSearch(q) {
    $("#q").value = q;
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    const list = DB.videos.map(v => {
      const hay = (v.t + " " + v.c + " " + v.k).toLowerCase();
      let sc = 0;
      for (const t of terms) { if (!hay.includes(t)) return null; sc += v.t.toLowerCase().includes(t) ? 2 : 1; }
      return [sc + Math.log1p(v.s) * 0.5, v];
    }).filter(Boolean).sort((a, b) => b[0] - a[0]).map(x => x[1]);
    renderGrid({ title: `Results for “${q}”`, sub: `${list.length} videos`, list, chips: false, emptyMsg: "No matches. Try a company or founder name." });
  }
  function viewImport(params) {
    gridState = null;
    // handoff from a youtube.com tab: #/import?yt=<11-char ids packed> (hash only, never sent to a server)
    const inc = params && params.get("yt");
    if (inc) {
      const ids = new Set([...ytSeen, ...unpack(inc.replace(/[^A-Za-z0-9_-]/g, ""))]);
      ytSeen = ids; store.set("ft-yt", [...ids].join(""));
      window.history.replaceState(null, "", "#/import");
      renderSide("#/import");
    }
    const inIdx = DB.videos.filter(v => ytSeen.has(v.id)).length;
    main.innerHTML = `<div class="about">
      <h2>Hide what you've already watched on YouTube</h2>
      <p>YouTube doesn't let other sites read your watch history, so this uses your Google Takeout export. The file is read <b>in this browser only</b>. Nothing is uploaded, and only the video IDs are kept.</p>
      <ol>
        <li>Open <a href="https://takeout.google.com/settings/takeout/custom/youtube" target="_blank" rel="noopener">Google Takeout for YouTube</a>.</li>
        <li>Click <b>All YouTube data included</b>, deselect everything, then tick only <b>history</b>.</li>
        <li>Optional: under <b>Multiple formats</b>, set history to JSON (HTML works too).</li>
        <li>Create the export, download the zip, and unzip it. The file is <code>Takeout/YouTube and YouTube Music/history/watch-history.json</code> (or <code>.html</code>).</li>
        <li>Pick that file below.</li>
      </ol>
      <p><label class="btn file"><input type="file" id="ytFile" accept=".json,.html,.htm" multiple hidden>Choose watch-history file</label></p>
      <p id="ytStatus" class="sub">${ytSeen.size ? `${ytSeen.size.toLocaleString()} watched videos imported. <b>${inIdx.toLocaleString()}</b> of them are on FounderTube and ${showYt ? "are currently shown (with a watched bar)" : "are hidden from Home, topics, For You and Up next"}.` : "No history imported yet."}</p>
      ${ytSeen.size ? `<p><button class="btn" id="ytToggle">${showYt ? "Hide them again" : "Show them anyway"}</button> <button class="btn" id="ytClear">Forget imported history</button></p>` : ""}
    </div>`;
    $("#ytFile").onchange = async e => {
      const ids = new Set(ytSeen);
      for (const f of e.target.files) {
        const txt = await f.text();
        for (const m of txt.matchAll(/watch\?v(?:=|\\u003d)([A-Za-z0-9_-]{11})/g)) ids.add(m[1]);
      }
      ytSeen = ids; store.set("ft-yt", [...ids].join(""));
      viewImport(); renderSide("#/import");
    };
    const t = $("#ytToggle"); if (t) t.onclick = () => { showYt = !showYt; store.set("ft-yt-show", showYt); viewImport(); };
    const c = $("#ytClear"); if (c) c.onclick = () => { ytSeen = new Set(); store.set("ft-yt", ""); viewImport(); renderSide("#/import"); };
  }
  function viewAbout() {
    gridState = null;
    main.innerHTML = `<div class="about">
      <h2>What is this?</h2>
      <p>FounderTube is YouTube without the algorithm: startups and founders, plus the best talks, documentaries, explainers and classics on every subject Hacker News cares about. Every video here was recommended by real people on <a href="https://news.ycombinator.com" target="_blank" rel="noopener">Hacker News</a>: linked in a story or dropped in a comment as "you should watch this".</p>
      <p>How it was built: every HN story and comment since 2006 (from the open <code>open-index/hacker-news</code> archive) was scanned for YouTube links. Videos that at least two different people pointed to, or that hit the front page, were kept. Then Claude read each one, kept anything genuinely worth watching (dropping music videos, memes, ads and outrage segments) and tagged it with one of ${DB.topics.length} topics.</p>
      <p>Ranking is by how many distinct HN users recommended a video, plus the upvotes on stories that linked it. Thumbnails are the frame from the middle of the video, not the uploaded clickbait thumbnail. "For You" learns from what you open, entirely in your browser. No account, no tracking.</p>
      <p>Each video page shows the HN comments that recommended it, with links back to the threads.</p>
      <p>Two feeds also pull from outside HN: <b>Tech Time Machine</b> mixes in vintage archives (Computer History Museum, AT&amp;T Archives, AppleKeynotes, Charlie Rose's tech interviews, CuriousMarc, Apple Explained), and <b>Founders Up Close</b> searches YouTube for candid footage of famous founders. Claude screens those too, dropping AI-narrated compilations and clickbait, and estimates the year each one was filmed.</p>
      <p>Data: <a href="data/videos.json">videos.json</a> (the whole index, take it and build your own).</p>
    </div>`;
  }

  async function viewWatch(id) {
    const v = byId.get(id);
    if (!v) { main.innerHTML = `<div class="empty">That video isn't in the index. <a href="https://www.youtube.com/watch?v=${esc(id)}">Open on YouTube</a></div>`; return; }
    gridState = null;
    history = history.filter(h => h.id !== id).concat({ id, at: Math.floor(Date.now() / 1000) }).slice(-500);
    store.set("ft-history", history);
    const rel = related(v);
    main.innerHTML = `<div class="watch">
      <div class="primary">
        <div class="player">${v.e !== 0 ? `<iframe src="https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0&modestbranding=1" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen title="${esc(v.t)}"></iframe>`
          : `<div class="noembed"><div>This video can't be embedded.<br><br><a href="https://www.youtube.com/watch?v=${id}" target="_blank" rel="noopener">Watch it on YouTube</a></div></div>`}</div>
        <h1>${esc(v.t)}</h1>
        <div class="owner">${avatar(v.c)}<div><a class="name" href="#/c/${encodeURIComponent(v.c)}">${esc(v.c)}</a></div>
          <div class="acts">
            <button class="btn ${saved.has(id) ? "on" : ""}" id="saveBtn">${ic("save")}${saved.has(id) ? "Saved" : "Save"}</button>
            <a class="btn" href="https://www.youtube.com/watch?v=${id}" target="_blank" rel="noopener">${ic("yt")}YouTube</a>
            <button class="btn" id="hideBtn" title="Hide from Home and For You">${ic("x")}Not for me</button>
          </div></div>
        <div class="desc clip" id="desc"><b>${v.w ? fmtN(v.w) + " views · " : ""}${v.u || yr(v)}${v.x ? (v.y ? ` · footage from ~${v.y}` : "") : ` · <span class="hn">▲ ${v.p} HN recommender${v.p === 1 ? "" : "s"}</span>`} · <a href="#/t/${encodeURIComponent(v.k)}">${esc(v.k)}</a></b><span id="descTxt"></span></div>
        <div class="why" id="why">${v.x ? `<h3>${v.g ? "Founder footage" : "From the archive"}</h3><div class="sub">Not from Hacker News: ${v.g ? "found by searching YouTube for candid footage of famous founders, screened by Claude" : `pulled from the ${esc(v.c)} archive, screened by Claude`}.</div>` : `<h3>Why Hacker News recommends it</h3><div class="sub">Loading…</div>`}</div>
      </div>
      <aside class="upnext"><h4>Up next</h4>${rel.map(r => `<div class="rv" data-id="${r.id}">
        <div class="thumb"><img loading="lazy" src="${thumb(r.id)}" onerror="this.onerror=null;this.src='https://i.ytimg.com/vi/${r.id}/hqdefault.jpg'" alt="">${r.d ? `<span class="dur">${fmtDur(r.d)}</span>` : ""}</div>
        <div><h3 class="t">${esc(r.t)}</h3><div class="ch">${esc(r.c)}</div><div class="st">${r.x ? `${fmtN(r.w)} views · ${r.y || yr(r)}` : `<span class="hn">▲ ${r.p}</span> · ${yr(r)}`}</div></div></div>`).join("")}</aside>
    </div>`;
    window.scrollTo(0, 0);
    upNext = rel[0]?.id;
    $("#saveBtn").onclick = () => { saved.has(id) ? saved.delete(id) : saved.add(id); store.set("ft-saved", [...saved]); const b = $("#saveBtn"); b.classList.toggle("on"); b.innerHTML = ic("save") + (saved.has(id) ? "Saved" : "Save"); };
    $("#hideBtn").onclick = () => { hidden.add(id); store.set("ft-hidden", [...hidden]); $("#hideBtn").textContent = "Hidden"; };
    $("#desc").onclick = e => { if (e.target.closest("a")) return; $("#desc").classList.toggle("clip"); };
    const hn = await hnFor(id);
    if (location.hash !== `#/watch/${id}`) return;
    $("#descTxt").textContent = hn.desc ? "\n" + hn.desc : "";
    if (!hn.desc) $("#desc").classList.remove("clip");
    if (v.x) return;
    const stories = hn.stories.map(s => `<a class="story" href="https://news.ycombinator.com/item?id=${s.id}" target="_blank" rel="noopener">
      <div class="pts">▲ ${s.s}</div><div><div class="tt">${esc(s.t)}</div><div class="sm">${s.n} comments · by ${esc(s.by)} · ${ago(s.at)}</div></div></a>`).join("");
    const comments = hn.comments.map(c => `<div class="cm">${avatar(c.by)}<div style="min-width:0">
      <div class="by">${esc(c.by)}<span>${ago(c.at)}</span></div>
      <div class="x clip">${esc(c.x)}</div>
      <div class="lnk"><a href="https://news.ycombinator.com/item?id=${c.id}" target="_blank" rel="noopener">View on Hacker News ↗</a></div></div></div>`).join("");
    $("#why").innerHTML = `<h3>Why Hacker News recommends it</h3>
      <div class="sub">${v.p} people on HN pointed to this video${hn.stories.length ? `, and it was submitted as a story ${hn.stories.length === 1 ? "once" : hn.stories.length + " times"}` : ""}.</div>
      ${stories}${comments}`;
    main.querySelectorAll(".cm .x").forEach(x => x.onclick = () => x.classList.toggle("clip"));
  }
  function related(v) {
    const s = seen();
    return DB.videos.filter(x => x.id !== v.id && ok(x)).map(x => {
      let sc = Math.log1p(x.s);
      if (x.c === v.c) sc += 2.5;
      if (x.k === v.k) sc += 2;
      if (s.has(x.id)) sc -= 3;
      sc += (crc32(x.id + v.id) % 100) / 100;
      return [sc, x];
    }).sort((a, b) => b[0] - a[0]).slice(0, 20).map(x => x[1]);
  }

  // ---------- sidebar ----------
  function renderSide(path) {
    const link = (href, icon, label, n = "") => `<a href="${href}" class="${path === href ? "on" : ""}">${ic(icon)}<span>${esc(label)}</span>${n !== "" ? `<span class="n">${n}</span>` : ""}</a>`;
    side.innerHTML = link("#/", "home", "Home") + link("#/foryou", "you", "For You") +
      link("#/?sort=recent", "fire", "Recently shared") + link("#/?sort=long", "clock", "Deep dives") +
      `<hr><h4>Feeds</h4>` + FEEDS.map((f, i) => link(`#/feed/${f.k}`, "shuffle", `${i + 1}. ${f.n}`)).join("") +
      "<hr>" + link("#/history", "hist", "History") + link("#/saved", "save", "Watch later", saved.size || "") +
      link("#/import", "yt", ytSeen.size ? "YouTube history" : "Hide YouTube-watched", ytSeen.size ? DB.videos.filter(v => ytSeen.has(v.id)).length : "") +
      `<hr><h4>Topics</h4>` + DB.topics.map(([t, n]) => link(`#/t/${encodeURIComponent(t)}`, "dot", t, n)).join("") +
      "<hr>" + link("#/about", "info", "About") +
      `<div class="foot">Mostly videos real people recommended on Hacker News, plus vintage archives and founder footage. Inspired by <a href="https://karpathy.bearblog.dev/hacker-tube/" target="_blank" rel="noopener">HackerTube</a>.</div>`;
  }

  // ---------- router ----------
  let upNext = null, selected = -1;
  function route() {
    const h = location.hash.slice(1) || "/";
    const [path, qs] = h.split("?");
    const params = new URLSearchParams(qs || "");
    document.body.classList.remove("menu-open");
    renderSide("#" + h);
    const seg = path.split("/").filter(Boolean).map(decodeURIComponent);
    if (seg[0] === "watch" && seg[1]) viewWatch(seg[1]);
    else if (seg[0] === "t" && seg[1]) viewTopic(seg[1], params);
    else if (seg[0] === "c" && seg[1]) viewChannel(seg[1]);
    else if (seg[0] === "foryou") viewForYou();
    else if (seg[0] === "feeds") viewFeed(FEEDS[0].k);
    else if (seg[0] === "feed" && seg[1]) viewFeed(seg[1]);
    else if (seg[0] === "history") viewHistory();
    else if (seg[0] === "saved") viewSaved();
    else if (seg[0] === "about") viewAbout();
    else if (seg[0] === "import") viewImport(params);
    else if (seg[0] === "search") viewSearch(params.get("q") || "");
    else viewHome(params);
    const t = seg[0] === "watch" ? byId.get(seg[1])?.t : seg[0] === "feed" ? FEEDS.find(f => f.k === seg[1])?.n : seg[1] || ({ feeds: "Feeds", foryou: "For You", history: "History", saved: "Watch later", about: "About", search: params.get("q") }[seg[0]]);
    document.title = t ? `${t} · FounderTube` : "FounderTube";
    if (seg[0] !== "watch") window.scrollTo(0, 0);
  }

  main.addEventListener("click", e => {
    const sb = e.target.closest(".seenbtn");
    if (sb) {
      const vc = sb.closest(".vc"); marked.add(vc.dataset.id); store.set("ft-marked", [...marked]);
      vc.classList.add("gone"); setTimeout(() => vc.remove(), 180); return;
    }
    const c = e.target.closest(".vc,.rv");
    if (c && !e.target.closest("a")) location.hash = `#/watch/${c.dataset.id}`;
  });
  $("#searchForm").onsubmit = e => { e.preventDefault(); const q = $("#q").value.trim(); if (q) location.hash = `#/search?q=${encodeURIComponent(q)}`; $("#q").blur(); };
  $("#menu").onclick = () => document.body.classList.toggle(window.innerWidth <= 800 ? "menu-open" : "collapsed");
  const toggleTheme = () => {
    const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    const nxt = cur === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = nxt; try { localStorage.setItem("ft-theme", nxt); } catch {}
  };
  $("#theme").onclick = toggleTheme;
  const keys = $("#keys");
  $("#help").onclick = () => keys.hidden = false;
  $("#keysClose").onclick = () => keys.hidden = true;
  keys.onclick = e => { if (e.target === keys) keys.hidden = true; };

  function select(i) {
    const cards = main.querySelectorAll(".vc");
    if (!cards.length) return;
    selected = Math.max(0, Math.min(cards.length - 1, i));
    cards.forEach(c => c.classList.remove("sel"));
    const c = cards[selected]; c.classList.add("sel"); c.scrollIntoView({ block: "nearest", behavior: "smooth" });
    if (selected > cards.length - 6) moreCards();
  }
  let gPending = false;
  document.addEventListener("keydown", e => {
    if (e.target.matches("input,textarea") || e.metaKey || e.ctrlKey || e.altKey) { if (e.key === "Escape") e.target.blur(); return; }
    if (gPending) { gPending = false; if (e.key === "h") location.hash = "#/"; if (e.key === "f") location.hash = "#/foryou"; return; }
    if (e.key === "/") { e.preventDefault(); $("#q").focus(); $("#q").select(); }
    else if (e.key === "?") keys.hidden = !keys.hidden;
    else if (e.key === "Escape") { if (!keys.hidden) keys.hidden = true; else if (location.hash.startsWith("#/watch")) window.history.back(); }
    else if (e.key === "j") select(selected + 1);
    else if (e.key === "k") select(selected - 1);
    else if (e.key === "Enter" && selected >= 0) { const c = main.querySelectorAll(".vc")[selected]; if (c) location.hash = `#/watch/${c.dataset.id}`; }
    else if (e.key === "N" && upNext) location.hash = `#/watch/${upNext}`;
    else if (e.key === "t") toggleTheme();
    else if (e.key === "g") gPending = true;
  });

  fetch("data/videos.json").then(r => r.json()).then(d => {
    DB = d; SHARDS = d.shards || 64;
    d.videos.forEach(v => byId.set(v.id, v));
    window.addEventListener("hashchange", route);
    route();
  }).catch(() => { main.innerHTML = '<div class="empty">Could not load the video index.</div>'; });
})();
