/**
 * هزازي سبورت — محرك صفحات الموقع العام للزوار (12 صفحة كاملة)
 */

import { mountSiteShell, renderAdSlot, getFavorites, toggleFavTeam, toggleFavMatch } from '../core/site-shell.js';
import { showToast, launchConfetti } from '../core/toast.js';
import { bindSlidingTabs, openModal } from '../core/modal.js';
import { renderRadarChart } from '../components/chart.js';
import { api } from '../services/api.js';

const PAGE = document.body.dataset.sitePage || 'home';

async function bootSite() {
  const { adsEnabled } = await mountSiteShell(PAGE);
  const root = document.getElementById('site-main');
  if (!root) return;

  const [matches, leagues, teams, players, news, standings] = await Promise.all([
    api.getMatches(), api.getLeagues(), api.getTeams(), api.getPlayers(), api.getNews(), api.getStandings()
  ]);

  const ctx = { root, adsEnabled, matches, leagues, teams, players, news, standings };

  const handlers = {
    home: renderHome,
    matches: renderMatchesPage,
    match: renderMatchDetailPublic,
    league: renderLeaguePublic,
    team: renderTeamPublic,
    player: renderPlayerPublic,
    news: renderNewsPublic,
    article: renderArticlePublic,
    search: renderSearchPublic,
    favorites: renderFavoritesPublic,
    pages: renderStaticPages
  };

  (handlers[PAGE] || renderHome)(ctx);
}

function matchCardHtml(m) {
  const isLive = m.status === 'live';
  const score = m.homeScore !== null ? `${m.homeScore} : ${m.awayScore}` : m.time;
  return `
    <a href="match.html?id=${m.id}" class="card card-hover" style="padding:16px;display:flex;flex-direction:column;gap:12px;${isLive ? 'border-color:rgba(255,77,94,0.5)' : ''}">
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px;color:var(--muted)">
        <span>${m.leagueFlag} ${m.leagueNameAr}</span>
        ${isLive ? `<span class="badge badge-live"><span class="live-dot"></span> ${m.minute}' LIVE</span>` : `<span class="badge badge-finished num">${m.date}</span>`}
      </div>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
        <div style="display:flex;align-items:center;gap:8px;flex:1">
          <span class="team-crest" style="background:${m.homeColor};width:30px;height:30px;font-size:10px">${m.homeShort}</span>
          <strong style="font-size:13px">${m.homeTeamAr}</strong>
        </div>
        <span class="score-num" style="font-size:18px;padding:4px 12px;border-radius:10px;background:var(--surface-2);color:${isLive ? 'var(--live)' : 'var(--text)'}">${score}</span>
        <div style="display:flex;align-items:center;gap:8px;flex:1;justify-content:flex-end">
          <strong style="font-size:13px">${m.awayTeamAr}</strong>
          <span class="team-crest" style="background:${m.awayColor};width:30px;height:30px;font-size:10px">${m.awayShort}</span>
        </div>
      </div>
    </a>
  `;
}

/* ==========================================================================
   1. الرئيسية للزوار (site/index.html)
   ========================================================================== */
function renderHome({ root, adsEnabled, matches, leagues, players, news, standings }) {
  const liveMatches = matches.filter((m) => m.status === 'live');
  const liveDate = liveMatches[0]?.date || matches[0]?.date;
  const topStandings = (standings['saudi-pro'] || []).slice(0, 5);
  const topScorers = [...players].sort((a, b) => b.stats.goals - a.stats.goals).slice(0, 5);
  const heroNews = news[0];

  root.innerHTML = `
    <!-- الهيرو بخلفية متدرجة وكرات ضوئية -->
    <section class="site-hero">
      <div style="display:grid;grid-template-columns:1.35fr 1fr;gap:var(--sp-6);align-items:center" class="hero-two-col">
        <div>
          <span class="badge badge-live" style="margin-bottom:12px"><span class="live-dot"></span> ${liveMatches.length} مباريات مباشرة الآن</span>
          <h1 style="font-size:clamp(1.6rem,3.4vw,2.4rem);font-weight:800;line-height:1.25;margin-bottom:12px">${heroNews.titleAr}</h1>
          <p style="color:var(--muted);margin-bottom:20px;max-width:520px">تابع النتائج المباشرة لحظة بلحظة، التشكيلات الرسمية، الإحصائيات التفصيلية، وترتيب أقوى الدوريات العربية والعالمية.</p>
          <div style="display:flex;gap:10px;flex-wrap:wrap">
            <a href="matches.html" class="btn btn-primary btn-gradient-shift">مباريات اليوم مباشر</a>
            <a href="article.html?id=${heroNews.id}" class="btn btn-secondary">اقرأ التغطية الكاملة</a>
          </div>
        </div>
        <div style="display:flex;flex-direction:column;gap:10px">
          ${liveMatches.slice(0, 2).map(matchCardHtml).join('')}
        </div>
      </div>
    </section>

    ${renderAdSlot('بانر قمة الجولة الرئيسي (Leaderboard 728×90)', adsEnabled)}

    <!-- مباريات اليوم مع تبويب (أمس / اليوم / غداً) -->
    <section>
      <div class="card-header">
        <h2 class="card-title">جدول المباريات</h2>
        <div class="segmented" id="home-day-tabs">
          <button type="button" class="seg-btn" data-hday="yesterday">أمس</button>
          <button type="button" class="seg-btn active" data-hday="today">اليوم</button>
          <button type="button" class="seg-btn" data-hday="tomorrow">غداً</button>
        </div>
      </div>
      <div id="home-day-matches" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(310px,1fr));gap:var(--sp-4)"></div>
    </section>

    <!-- أهم الأخبار بشبكة Bento (خبر كبير + أخبار أصغر) -->
    <section>
      <div class="card-header">
        <h2 class="card-title">أهم الأخبار الرياضية</h2>
        <a href="news.html" style="font-size:13px;color:var(--primary);font-weight:700">كل الأخبار ←</a>
      </div>
      <div class="bento-news-grid">
        <a href="article.html?id=${news[0].id}" class="card card-hover" style="padding:0;overflow:hidden;display:flex;flex-direction:column">
          <div style="position:relative;height:240px;background:${news[0].gradient};padding:20px;display:flex;align-items:flex-end;overflow:hidden">
            <img src="${news[0].image || '../assets/img/photos/news-derby-riyadh.jpg'}" alt="${news[0].titleAr}" loading="lazy" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">
            <div style="position:absolute;inset:0;background:linear-gradient(to top,rgba(10,18,36,0.82),transparent 55%)"></div>
            <span class="badge badge-gold" style="position:relative;z-index:2">${news[0].categoryAr}</span>
          </div>
          <div style="padding:20px">
            <h3 style="font-size:20px;font-weight:800;margin-bottom:8px">${news[0].titleAr}</h3>
            <div style="font-size:12px;color:var(--muted)">${news[0].authorAr} · <span class="num">${news[0].views.toLocaleString('en-US')}</span> مشاهدة</div>
          </div>
        </a>
        <div class="bento-news-side">
          ${news.slice(1, 5).map((n) => `
            <a href="article.html?id=${n.id}" class="card card-hover" style="padding:0;overflow:hidden;display:flex;flex-direction:column">
              <div style="position:relative;height:118px;background:${n.gradient};padding:12px;display:flex;align-items:flex-end;overflow:hidden">
                <img src="${n.image || '../assets/img/photos/news-cairo-derby.jpg'}" alt="${n.titleAr}" loading="lazy" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">
                <div style="position:absolute;inset:0;background:linear-gradient(to top,rgba(10,18,36,0.78),transparent 60%)"></div>
                <span class="badge badge-teal" style="position:relative;z-index:2;background:rgba(10,18,36,0.8)">${n.categoryAr}</span>
              </div>
              <div style="padding:12px">
                <h4 style="font-size:13px;font-weight:800;line-height:1.5">${n.titleAr}</h4>
              </div>
            </a>
          `).join('')}
        </div>
      </div>
    </section>

    <!-- ترتيب الدوريات المختصر + الهدافون -->
    <section style="display:grid;grid-template-columns:1.25fr 1fr;gap:var(--sp-6)" class="hero-two-col">
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">🇸🇦 ترتيب دوري روشن (مختصر)</h3>
          <a href="league.html?id=saudi-pro" style="font-size:12px;color:var(--primary);font-weight:700">الجدول الكامل ←</a>
        </div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>#</th><th>الفريق</th><th>لعب</th><th>الفارق</th><th>النقاط</th></tr></thead>
            <tbody>
              ${topStandings.map((r) => `
                <tr>
                  <td class="score-num">${r.rank}</td>
                  <td><a href="team.html?id=${r.teamId}" style="display:flex;align-items:center;gap:8px;font-weight:700"><span class="team-crest" style="background:${r.color};width:24px;height:24px;font-size:9px">${r.short}</span>${r.teamAr}</a></td>
                  <td class="num">${r.played}</td>
                  <td class="num">${r.gd > 0 ? '+' : ''}${r.gd}</td>
                  <td class="score-num" style="color:var(--primary)">${r.points}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">⚽ قائمة الهدافين</h3></div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${topScorers.map((p, i) => `
            <a href="player.html?id=${p.id}" style="display:flex;align-items:center;justify-content:space-between;padding:10px 12px;border-radius:12px;background:var(--surface-2)">
              <div style="display:flex;align-items:center;gap:10px">
                <span class="score-num" style="color:var(--primary)">#${i + 1}</span>
                <div><strong style="font-size:13px">${p.flag} ${p.nameAr}</strong><div style="font-size:11px;color:var(--muted)">${p.teamAr}</div></div>
              </div>
              <span class="badge badge-gold score-num">${p.stats.goals} هدف</span>
            </a>
          `).join('')}
        </div>
      </div>
    </section>
  `;

  function drawDay(which) {
    const base = new Date(`${liveDate}T12:00:00`);
    if (which === 'yesterday') base.setDate(base.getDate() - 1);
    if (which === 'tomorrow') base.setDate(base.getDate() + 1);
    const target = base.toISOString().slice(0, 10);
    const list = matches.filter((m) => m.date === target).slice(0, 6);
    document.getElementById('home-day-matches').innerHTML = list.map(matchCardHtml).join('') || `<p style="color:var(--muted)">لا توجد مباريات في هذا اليوم</p>`;
  }

  drawDay('today');
  document.querySelectorAll('[data-hday]').forEach((b) => {
    b.addEventListener('click', () => {
      document.querySelectorAll('[data-hday]').forEach((x) => x.classList.remove('active'));
      b.classList.add('active');
      drawDay(b.dataset.hday);
    });
  });
}

/* ==========================================================================
   2. صفحة المباريات (site/matches.html) — شريط أيام أفقي + فلتر بالدوري + تجميع
   ========================================================================== */
function renderMatchesPage({ root, adsEnabled, matches, leagues }) {
  const uniqueDates = [...new Set(matches.map((m) => m.date))].sort();
  let selectedDate = matches.find((m) => m.status === 'live')?.date || uniqueDates[0];
  let selectedLeague = 'all';

  function draw() {
    const filtered = matches.filter((m) => m.date === selectedDate && (selectedLeague === 'all' || m.leagueId === selectedLeague));
    const grouped = leagues.map((lg) => ({ lg, list: filtered.filter((m) => m.leagueId === lg.id) })).filter((g) => g.list.length);

    root.innerHTML = `
      <div class="page-header">
        <div><h1 class="page-title">جدول المباريات والنتائج المباشرة</h1><p class="page-subtitle">تحديث لحظي للنتائج بدون إعادة تحميل الصفحة</p></div>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-pub-live-refresh">↻ تحديث النتائج الآن</button>
      </div>

      <div style="display:flex;gap:8px;overflow-x:auto;padding-bottom:6px">
        ${uniqueDates.map((dt) => `<button type="button" class="date-pill ${dt === selectedDate ? 'active' : ''} num" data-pdate="${dt}">${dt}</button>`).join('')}
      </div>

      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="date-pill ${selectedLeague === 'all' ? 'active' : ''}" data-plg="all">كل الدوريات</button>
        ${leagues.map((lg) => `<button type="button" class="date-pill ${selectedLeague === lg.id ? 'active' : ''}" data-plg="${lg.id}">${lg.flag} ${lg.nameAr}</button>`).join('')}
      </div>

      ${renderAdSlot('إعلان بين جداول المباريات', adsEnabled)}

      <div style="display:flex;flex-direction:column;gap:var(--sp-6)">
        ${grouped.map((g) => `
          <section class="card">
            <div class="card-header">
              <a href="league.html?id=${g.lg.id}" class="card-title">${g.lg.flag} ${g.lg.nameAr}</a>
              <span class="badge badge-teal num">${g.list.length} مباريات</span>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px">
              ${g.list.map(matchCardHtml).join('')}
            </div>
          </section>
        `).join('') || `<div class="card empty-state"><p>لا توجد مباريات في هذا اليوم للدوري المحدد</p></div>`}
      </div>
    `;

    root.querySelectorAll('[data-pdate]').forEach((b) => b.addEventListener('click', () => { selectedDate = b.dataset.pdate; draw(); }));
    root.querySelectorAll('[data-plg]').forEach((b) => b.addEventListener('click', () => { selectedLeague = b.dataset.plg; draw(); }));
    document.getElementById('btn-pub-live-refresh')?.addEventListener('click', () => {
      showToast('تم تحديث النتائج الحية لحظياً ✔', '', 'success', 2000);
    });
  }
  draw();
}

/* ==========================================================================
   3. تفاصيل المباراة للجمهور (site/match.html) — تشكيلة، أحداث، إحصائيات، H2H، مشاركة وتوقع
   ========================================================================== */
function renderMatchDetailPublic({ root, matches }) {
  const id = new URLSearchParams(window.location.search).get('id') || 'm-101';
  const m = matches.find((x) => x.id === id) || matches[0];
  const d = m.detail;
  const fav = getFavorites();
  const isFav = fav.matches.includes(m.id);

  root.innerHTML = `
    <section class="match-hero-card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
        <a href="league.html?id=${m.leagueId}" class="badge badge-teal">${m.leagueFlag} ${m.leagueNameAr}</a>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn btn-secondary btn-sm" id="btn-fav-match">${isFav ? '★ في المفضلة' : '☆ متابعة المباراة'}</button>
          <button type="button" class="btn btn-primary btn-sm" id="btn-share-match">مشاركة بطاقة النتيجة</button>
        </div>
      </div>

      <div class="match-hero-scoreboard">
        <a href="team.html?id=${m.homeTeamId}" class="hero-team-block">
          <div class="team-crest lg" style="background:${m.homeColor}">${m.homeShort}</div>
          <h2 style="font-size:20px;font-weight:800">${m.homeTeamAr}</h2>
        </a>
        <div class="hero-score-center">
          <div class="hero-score-digits">${m.homeScore !== null ? `${m.homeScore} : ${m.awayScore}` : m.time}</div>
          ${m.status === 'live' ? `<span class="badge badge-live"><span class="live-dot"></span> الدقيقة ${m.minute}'</span>` : `<span class="badge badge-finished num">${m.date}</span>`}
        </div>
        <a href="team.html?id=${m.awayTeamId}" class="hero-team-block">
          <div class="team-crest lg" style="background:${m.awayColor}">${m.awayShort}</div>
          <h2 style="font-size:20px;font-weight:800">${m.awayTeamAr}</h2>
        </a>
      </div>

      <div class="match-meta-strip">
        <span>🏟️ ${m.stadiumAr}</span><span>⚖️ ${d.refereeAr}</span><span>👥 ${d.attendance}</span><span>🌤️ ${d.weatherAr}</span>
      </div>
    </section>

    <!-- توقع نتيجة المباراة للجمهور -->
    <section class="card" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px">
      <div><h3 class="card-title">🎯 من تتوقع أن يفوز بالمباراة؟</h3><p class="card-subtitle">شارك برأيك مع ${d.predictions.votesTotal.toLocaleString('en-US')} مشجع</p></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn btn-secondary btn-sm" data-vote="${m.homeTeamAr}">فوز ${m.homeTeamAr} (${d.predictions.homeWinPct}%)</button>
        <button type="button" class="btn btn-secondary btn-sm" data-vote="التعادل">تعادل (${d.predictions.drawPct}%)</button>
        <button type="button" class="btn btn-secondary btn-sm" data-vote="${m.awayTeamAr}">فوز ${m.awayTeamAr} (${d.predictions.awayWinPct}%)</button>
      </div>
    </section>

    <nav class="tabs-nav" id="pub-match-tabs">
      <button type="button" class="tab-btn active" data-tab="events">الأحداث</button>
      <button type="button" class="tab-btn" data-tab="lineups">التشكيلة</button>
      <button type="button" class="tab-btn" data-tab="stats">الإحصائيات</button>
      <button type="button" class="tab-btn" data-tab="h2h">المواجهات H2H</button>
    </nav>
    <div id="pub-match-panel"></div>
  `;

  function drawSub(t) {
    const p = document.getElementById('pub-match-panel');
    if (t === 'events') {
      p.innerHTML = `<div class="card" style="display:flex;flex-direction:column;gap:10px">${d.events.map((ev) => `
        <div style="display:flex;justify-content:space-between;padding:12px;border-radius:12px;background:var(--surface-2)">
          <div><strong class="num" style="color:var(--primary)">${ev.minute}'</strong> · <strong>${ev.playerAr}</strong> <span style="font-size:12px;color:var(--muted)">(${ev.noteAr})</span></div>
          <span class="badge badge-teal">${ev.team === 'home' ? m.homeTeamAr : m.awayTeamAr}</span>
        </div>`).join('')}</div>`;
    } else if (t === 'lineups') {
      p.innerHTML = `
        <div class="card">
          <div class="football-pitch">
            <div class="pitch-lines"><div class="pitch-box-top"></div><div class="pitch-midline"></div><div class="pitch-center-circle"></div><div class="pitch-box-bottom"></div></div>
            ${d.homeLineup.map((pl) => `<div class="pitch-player-node" style="left:${pl.x}%;top:${pl.y}%"><div class="pitch-player-shirt" style="background:${m.homeColor}">${pl.num}</div><span class="pitch-player-label">${pl.nameAr}</span></div>`).join('')}
          </div>
        </div>`;
    } else if (t === 'stats') {
      p.innerHTML = `<div class="card" style="display:flex;flex-direction:column;gap:12px">${d.stats.map((s) => {
        const hp = Math.round((s.home / ((s.home + s.away) || 1)) * 100);
        return `<div><div style="display:flex;justify-content:space-between;margin-bottom:4px"><strong class="score-num" style="color:var(--primary)">${s.home}</strong><span>${s.labelAr}</span><strong class="score-num" style="color:var(--accent)">${s.away}</strong></div><div class="stat-dual-bar"><div style="width:${hp}%;background:var(--primary)"></div><div style="width:${100 - hp}%;background:var(--accent)"></div></div></div>`;
      }).join('')}</div>`;
    } else {
      p.innerHTML = `<div class="card" style="display:flex;flex-direction:column;gap:10px">${d.h2h.lastMeetings.map((x) => `
        <div style="display:flex;justify-content:space-between;padding:10px 14px;border-radius:10px;background:var(--surface-2)"><span class="num">${x.date} · ${x.comp}</span><strong class="score-num">${m.homeTeamAr} ${x.score} ${m.awayTeamAr}</strong></div>`).join('')}</div>`;
    }
  }

  bindSlidingTabs(document.getElementById('pub-match-tabs'), drawSub);
  drawSub('events');

  document.getElementById('btn-fav-match')?.addEventListener('click', (e) => {
    const added = toggleFavMatch(m.id);
    e.target.textContent = added ? '★ في المفضلة' : '☆ متابعة المباراة';
  });

  document.getElementById('btn-share-match')?.addEventListener('click', () => {
    navigator.clipboard?.writeText(window.location.href);
    showToast('تم نسخ رابط وبطاقة مشاركة المباراة ✔', 'جاهزة للمشاركة على واتساب ومنصات التواصل', 'success');
  });

  root.querySelectorAll('[data-vote]').forEach((b) => {
    b.addEventListener('click', () => {
      launchConfetti();
      showToast(`تم تسجيل توقعك: ${b.dataset.vote} 🎯`, 'شكراً لمشاركتك في توقعات هزازي سبورت', 'success');
    });
  });
}

/* ==========================================================================
   4. صفحة الدوري (site/league.html)
   ========================================================================== */
function renderLeaguePublic({ root, leagues, standings, matches, players, teams, news }) {
  let lid = new URLSearchParams(window.location.search).get('id') || 'saudi-pro';
  const lg = leagues.find((l) => l.id === lid) || leagues[0];
  const rows = standings[lg.id] || [];
  const lgMatches = matches.filter((m) => m.leagueId === lg.id);
  const lgScorers = players.filter((p) => p.leagueId === lg.id).sort((a, b) => b.stats.goals - a.stats.goals).slice(0, 8);
  const lgTeams = teams.filter((t) => t.leagueId === lg.id);

  root.innerHTML = `
    <div style="display:flex;gap:8px;flex-wrap:wrap">
      ${leagues.map((l) => `<a href="league.html?id=${l.id}" class="date-pill ${l.id === lg.id ? 'active' : ''}">${l.flag} ${l.nameAr}</a>`).join('')}
    </div>
    <section class="site-hero" style="padding:28px">
      <h1 class="page-title">${lg.flag} ${lg.nameAr}</h1>
      <p class="page-subtitle">${lg.countryAr} · موسم ${lg.season} · ${lg.teamsCount} فريقاً</p>
    </section>

    <div class="card">
      <div class="card-header"><h2 class="card-title">جدول الترتيب</h2></div>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>#</th><th>الفريق</th><th>لعب</th><th>فوز</th><th>تعادل</th><th>خسارة</th><th>الفارق</th><th>النقاط</th></tr></thead>
        <tbody>${rows.map((r) => `<tr><td class="score-num">${r.rank}</td><td><a href="team.html?id=${r.teamId}" style="font-weight:700">${r.teamAr}</a></td><td class="num">${r.played}</td><td class="num">${r.won}</td><td class="num">${r.drawn}</td><td class="num">${r.lost}</td><td class="num">${r.gd}</td><td class="score-num" style="color:var(--primary)">${r.points}</td></tr>`).join('')}</tbody>
      </table></div>
    </div>

    <div style="display:grid;grid-template-columns:1.2fr 1fr;gap:var(--sp-6)" class="hero-two-col">
      <section class="card"><div class="card-header"><h3 class="card-title">مباريات الدوري</h3></div><div style="display:flex;flex-direction:column;gap:10px">${lgMatches.slice(0, 5).map(matchCardHtml).join('')}</div></section>
      <section class="card"><div class="card-header"><h3 class="card-title">الهدافون والفرق</h3></div>
        <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:16px">${lgScorers.slice(0, 5).map((p) => `<a href="player.html?id=${p.id}" style="display:flex;justify-content:space-between;padding:8px 12px;border-radius:10px;background:var(--surface-2)"><strong>${p.nameAr}</strong><span class="badge badge-gold score-num">${p.stats.goals}</span></a>`).join('')}</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">${lgTeams.map((t) => `<a href="team.html?id=${t.id}" class="badge badge-finished">${t.nameAr}</a>`).join('')}</div>
      </section>
    </div>
  `;
}

/* ==========================================================================
   5. صفحة الفريق (site/team.html) — مع زر «تابع الفريق ★»
   ========================================================================== */
function renderTeamPublic({ root, teams, players, matches, standings }) {
  const tid = new URLSearchParams(window.location.search).get('id') || 'hilal';
  const tm = teams.find((t) => t.id === tid) || teams[0];
  const squad = players.filter((p) => p.teamId === tm.id);
  const tMatches = matches.filter((m) => m.homeTeamId === tm.id || m.awayTeamId === tm.id);
  const rank = (standings[tm.leagueId] || []).find((r) => r.teamId === tm.id);
  const isFav = getFavorites().teams.includes(tm.id);

  root.innerHTML = `
    <section class="card" style="position:relative;overflow:hidden;background:linear-gradient(135deg,${tm.color}44,var(--surface));display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:16px">
      <img src="${tm.stadiumImage || '../assets/img/photos/stadium-modern.jpg'}" alt="${tm.stadiumAr}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:0.22;pointer-events:none">
      <div style="display:flex;align-items:center;gap:16px;position:relative;z-index:2">
        <div class="team-crest lg" style="background:${tm.color}">${tm.short}</div>
        <div>
          <h1 class="page-title">${tm.nameAr}</h1>
          <p class="page-subtitle">المدرب: ${tm.coachAr} · الملعب: ${tm.stadiumAr} · المركز الحالي: #${rank?.rank || '—'}</p>
        </div>
      </div>
      <button type="button" class="btn ${isFav ? 'btn-primary' : 'btn-secondary'}" id="btn-follow-team" style="position:relative;z-index:2">${isFav ? '★ متابَع في المفضلة' : '☆ تابع الفريق'}</button>
    </section>

    <div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-6)" class="hero-two-col">
      <section class="card">
        <div class="card-header"><h3 class="card-title">تشكيلة اللاعبين</h3></div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${(squad.length ? squad : players.slice(0, 6)).map((p) => `
            <a href="player.html?id=${p.id}" style="display:flex;justify-content:space-between;padding:10px 12px;border-radius:10px;background:var(--surface-2)">
              <span><strong class="num" style="color:var(--primary)">#${p.number}</strong> ${p.nameAr}</span>
              <span class="badge badge-teal num">${p.pos} · ⭐ ${p.stats.rating}</span>
            </a>
          `).join('')}
        </div>
      </section>
      <section class="card">
        <div class="card-header"><h3 class="card-title">مباريات الفريق</h3></div>
        <div style="display:flex;flex-direction:column;gap:10px">${tMatches.slice(0, 5).map(matchCardHtml).join('')}</div>
      </section>
    </div>
  `;

  document.getElementById('btn-follow-team')?.addEventListener('click', (e) => {
    const added = toggleFavTeam(tm.id, tm.nameAr);
    e.target.textContent = added ? '★ متابَع في المفضلة' : '☆ تابع الفريق';
    e.target.className = `btn ${added ? 'btn-primary' : 'btn-secondary'}`;
  });
}

/* ==========================================================================
   6. صفحة اللاعب (site/player.html) — بطاقة بتدرج + رقم 8% + رادار المهارات
   ========================================================================== */
function renderPlayerPublic({ root, players }) {
  const pid = new URLSearchParams(window.location.search).get('id') || 'p-01';
  const p = players.find((x) => x.id === pid) || players[0];

  root.innerHTML = `
    <section class="card" style="position:relative;overflow:hidden;background:linear-gradient(135deg,${p.teamColor}44,var(--surface) 70%);padding:32px">
      <span class="score-num" style="position:absolute;bottom:-24px;inset-inline-end:24px;font-size:160px;opacity:0.08;line-height:1">${p.number}</span>
      <div style="display:flex;align-items:center;gap:22px;flex-wrap:wrap;position:relative;z-index:2">
        <img src="${p.photo || '../assets/img/photos/player-portrait.jpg'}" alt="${p.nameAr}" style="width:112px;height:112px;border-radius:22px;object-fit:cover;border:2.5px solid var(--primary);box-shadow:var(--shadow-lg)">
        <div>
          <span class="badge badge-gold" style="margin-bottom:8px">${p.flag} ${p.nationalityAr} · ${p.pos}</span>
          <h1 class="page-title">${p.nameAr}</h1>
          <p class="page-subtitle"><a href="team.html?id=${p.teamId}" style="color:var(--primary);font-weight:700">${p.teamAr}</a> · ${p.nameEn}</p>
        </div>
      </div>
      <div style="display:flex;gap:18px;flex-wrap:wrap;margin-top:16px;font-size:13px">
        <span>العمر: <strong class="num">${p.age}</strong></span>
        <span>الطول: <strong>${p.height}</strong></span>
        <span>الوزن: <strong>${p.weight}</strong></span>
        <span>القدم: <strong>${p.foot}</strong></span>
        <span>القيمة السوقية: <strong class="num" style="color:var(--primary)">${p.marketValue}</strong></span>
      </div>
    </section>

    <div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-6)" class="hero-two-col">
      <section class="card" style="text-align:center">
        <div class="card-header"><h3 class="card-title">رادار مهارات اللاعب</h3></div>
        ${renderRadarChart(p.radar, '#19D3C5', 260)}
      </section>
      <section class="card">
        <div class="card-header"><h3 class="card-title">إحصائيات الموسم الحالي</h3></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
          <div style="padding:16px;border-radius:12px;background:var(--surface-2)"><div style="font-size:12px;color:var(--muted)">المباريات</div><div class="score-num" style="font-size:28px">${p.stats.apps}</div></div>
          <div style="padding:16px;border-radius:12px;background:var(--surface-2)"><div style="font-size:12px;color:var(--muted)">الأهداف</div><div class="score-num" style="font-size:28px;color:var(--primary)">${p.stats.goals}</div></div>
          <div style="padding:16px;border-radius:12px;background:var(--surface-2)"><div style="font-size:12px;color:var(--muted)">صناعة الأهداف</div><div class="score-num" style="font-size:28px">${p.stats.assists}</div></div>
          <div style="padding:16px;border-radius:12px;background:var(--surface-2)"><div style="font-size:12px;color:var(--muted)">التقييم العام</div><div class="score-num" style="font-size:28px;color:var(--gold)">${p.stats.rating}</div></div>
        </div>
      </section>
    </div>
  `;
}

/* ==========================================================================
   7. صفحة الأخبار (site/news.html) — فلتر التصنيف + تحميل المزيد (Infinite Scroll)
   ========================================================================== */
function renderNewsPublic({ root, news }) {
  let cat = 'all';
  let visibleCount = 6;
  const cats = ['all', ...new Set(news.map((n) => n.categoryAr))];

  function draw() {
    const filtered = news.filter((n) => cat === 'all' || n.categoryAr === cat);
    const slice = filtered.slice(0, visibleCount);

    root.innerHTML = `
      <div class="page-header"><div><h1 class="page-title">الأخبار والتحليلات الرياضية</h1><p class="page-subtitle">تغطية متواصلة لأهم البطولات العربية والأوروبية</p></div></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        ${cats.map((c) => `<button type="button" class="date-pill ${cat === c ? 'active' : ''}" data-ncat="${c}">${c === 'all' ? 'كل الأخبار' : c}</button>`).join('')}
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:var(--sp-4)">
        ${slice.map((n) => `
          <a href="article.html?id=${n.id}" class="card card-hover" style="padding:0;overflow:hidden;display:flex;flex-direction:column">
            <div style="position:relative;height:176px;background:${n.gradient};padding:14px;display:flex;align-items:flex-end;overflow:hidden">
              <img src="${n.image || '../assets/img/photos/news-derby-riyadh.jpg'}" alt="${n.titleAr}" loading="lazy" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">
              <div style="position:absolute;inset:0;background:linear-gradient(to top,rgba(10,18,36,0.75),transparent 55%)"></div>
              <span class="badge badge-teal" style="position:relative;z-index:2;background:rgba(10,18,36,0.8)">${n.categoryAr}</span>
            </div>
            <div style="padding:16px;flex:1;display:flex;flex-direction:column;justify-content:space-between;gap:10px">
              <h3 style="font-size:16px;font-weight:800;line-height:1.45">${n.titleAr}</h3>
              <div style="font-size:12px;color:var(--muted)">${n.authorAr} · ${n.publishedAt}</div>
            </div>
          </a>
        `).join('')}
      </div>
      ${visibleCount < filtered.length ? `<div style="text-align:center"><button type="button" class="btn btn-secondary" id="btn-load-more-news">تحميل المزيد من الأخبار (${filtered.length - visibleCount})</button></div>` : ''}
    `;

    root.querySelectorAll('[data-ncat]').forEach((b) => b.addEventListener('click', () => { cat = b.dataset.ncat; visibleCount = 6; draw(); }));
    document.getElementById('btn-load-more-news')?.addEventListener('click', () => { visibleCount += 6; draw(); });
  }
  draw();
}

/* ==========================================================================
   8. صفحة الخبر (site/article.html) — شريط تقدم القراءة + معرض Lightbox + إعلان داخل النص
   ========================================================================== */
function renderArticlePublic({ root, adsEnabled, news }) {
  const id = new URLSearchParams(window.location.search).get('id') || 'news-1';
  const art = news.find((n) => n.id === id) || news[0];

  // شريط تقدم القراءة أعلى الصفحة
  const prog = document.createElement('div');
  prog.className = 'reading-progress-bar';
  document.body.appendChild(prog);
  window.addEventListener('scroll', () => {
    const h = document.documentElement.scrollHeight - window.innerHeight;
    prog.style.width = `${h > 0 ? Math.min(100, (window.scrollY / h) * 100) : 0}%`;
  });

  root.innerHTML = `
    <article style="max-width:860px;margin-inline:auto;width:100%;display:flex;flex-direction:column;gap:var(--sp-6)">
      <div>
        <span class="badge badge-teal" style="margin-bottom:10px">${art.categoryAr}</span>
        <h1 class="page-title" style="font-size:clamp(1.6rem,3.4vw,2.3rem)">${art.titleAr}</h1>
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-top:12px;color:var(--muted);font-size:13px">
          <span>بقلم: <strong style="color:var(--text)">${art.authorAr}</strong> · ${art.publishedAt} · <span class="num">${art.views.toLocaleString('en-US')}</span> مشاهدة</span>
          <button type="button" class="btn btn-secondary btn-sm" id="btn-share-art">مشاركة الخبر</button>
        </div>
      </div>

      <!-- معرض صور بتكبير (Lightbox) -->
      <div style="display:grid;grid-template-columns:2fr 1fr;gap:10px">
        <div data-lightbox="صورة التغطية الرئيسية — عدسة هزازي سبورت" data-lb-src="${art.image || '../assets/img/photos/news-derby-riyadh.jpg'}" style="position:relative;height:310px;border-radius:18px;overflow:hidden;cursor:zoom-in;padding:16px;display:flex;align-items:flex-end">
          <img src="${art.image || '../assets/img/photos/news-derby-riyadh.jpg'}" alt="${art.titleAr}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">
          <span class="badge badge-finished" style="position:relative;z-index:2;background:rgba(10,18,36,0.78);color:#fff">🔍 اضغط للتكبير (Lightbox)</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:10px">
          <div data-lightbox="لقطة تكتيكية من الشوط الأول" data-lb-src="../assets/img/photos/stadium-modern.jpg" style="flex:1;border-radius:14px;overflow:hidden;cursor:zoom-in;position:relative">
            <img src="../assets/img/photos/stadium-modern.jpg" alt="الملعب" loading="lazy" style="width:100%;height:100%;object-fit:cover">
          </div>
          <div data-lightbox="تفاعل الجماهير ولقطة من اللقاء" data-lb-src="../assets/img/photos/news-anfield-clash.jpg" style="flex:1;border-radius:14px;overflow:hidden;cursor:zoom-in;position:relative">
            <img src="../assets/img/photos/news-anfield-clash.jpg" alt="لقطة المباراة" loading="lazy" style="width:100%;height:100%;object-fit:cover">
          </div>
        </div>
      </div>

      <div class="card" style="font-size:16px;line-height:2;display:flex;flex-direction:column;gap:18px">
        <p>شهدت المواجهة المرتقبة إثارة استثنائية منذ صافرة البداية، حيث قدّم الفريقان أداءً هجومياً مفتوحاً وسط حضور جماهيري غفير ملأ المدرجات بالكامل، مع تغطية لحظية عبر منظومة هزازي سبورت.</p>
        ${renderAdSlot('إعلان داخل الخبر (بعد الفقرة الأولى)', adsEnabled)}
        <p>وعلى الصعيد التكتيكي، نجح خط الوسط في فرض إيقاع سريع عبر التمريرات القصيرة والضغط العالي في الثلث الأخير، ما أثمر عن فرص محققة وتفوق واضح في نسبة الاستحواذ والتسديدات على المرمى.</p>
        <blockquote style="padding:16px 20px;border-inline-start:4px solid var(--primary);background:var(--surface-2);border-radius:12px;font-weight:700">
          «الجماهير كانت اللاعب رقم 12 الليلة، وسنواصل العمل بنفس الروح في الجولات المقبلة».
        </blockquote>
        <p>وتترقّب الجماهير الآن تحديثات جدول الترتيب وأرقام الهدافين بعد هذه الجولة الحاسمة، مع استمرار التغطية المباشرة لكافة المباريات القادمة.</p>
      </div>

      <section class="card">
        <div class="card-header"><h3 class="card-title">أخبار ذات صلة</h3></div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px">
          ${news.filter((n) => n.id !== art.id).slice(0, 3).map((n) => `<a href="article.html?id=${n.id}" style="padding:12px;border-radius:12px;background:var(--surface-2);font-weight:700;font-size:13px">${n.titleAr}</a>`).join('')}
        </div>
      </section>
    </article>
  `;

  document.getElementById('btn-share-art')?.addEventListener('click', () => {
    navigator.clipboard?.writeText(window.location.href);
    showToast('تم نسخ رابط الخبر للمشاركة ✔', '', 'success');
  });

  root.querySelectorAll('[data-lightbox]').forEach((box) => {
    box.addEventListener('click', () => {
      openModal({
        title: box.dataset.lightbox,
        maxWidth: '760px',
        bodyHtml: `<img src="${box.dataset.lbSrc}" alt="${box.dataset.lightbox}" style="width:100%;max-height:70vh;object-fit:cover;border-radius:16px">`
      });
    });
  });
}

/* ==========================================================================
   9. صفحة البحث اللحظي (site/search.html) — اقتراحات مجمّعة (فرق، لاعبون، أخبار)
   ========================================================================== */
function renderSearchPublic({ root, teams, players, news, matches }) {
  root.innerHTML = `
    <section class="card" style="max-width:860px;margin-inline:auto;width:100%">
      <h1 class="page-title" style="margin-bottom:14px">البحث الفوري في هزازي سبورت</h1>
      <input type="search" id="pub-search-inp" class="input" style="height:54px;font-size:16px" placeholder="اكتب اسم فريق، لاعب، أو خبر... (مثال: الهلال، صلاح، الكلاسيكو)" autofocus>
      <div id="pub-search-results" style="margin-top:20px;display:flex;flex-direction:column;gap:20px"></div>
    </section>
  `;

  const inp = document.getElementById('pub-search-inp');
  const out = document.getElementById('pub-search-results');

  function run(q) {
    const t = q.trim().toLowerCase();
    const fTeams = teams.filter((x) => !t || `${x.nameAr} ${x.nameEn}`.toLowerCase().includes(t)).slice(0, 4);
    const fPlayers = players.filter((x) => !t || `${x.nameAr} ${x.nameEn} ${x.teamAr}`.toLowerCase().includes(t)).slice(0, 4);
    const fNews = news.filter((x) => !t || x.titleAr.toLowerCase().includes(t)).slice(0, 4);

    out.innerHTML = `
      <div>
        <h3 style="font-size:14px;color:var(--primary);margin-bottom:8px">الفرق (${fTeams.length})</h3>
        <div style="display:flex;gap:8px;flex-wrap:wrap">${fTeams.map((x) => `<a href="team.html?id=${x.id}" class="btn btn-secondary btn-sm">${x.nameAr}</a>`).join('') || '<span style="color:var(--muted);font-size:12px">لا توجد نتائج</span>'}</div>
      </div>
      <div>
        <h3 style="font-size:14px;color:var(--primary);margin-bottom:8px">اللاعبون (${fPlayers.length})</h3>
        <div style="display:flex;gap:8px;flex-wrap:wrap">${fPlayers.map((x) => `<a href="player.html?id=${x.id}" class="btn btn-secondary btn-sm">${x.flag} ${x.nameAr} (${x.teamAr})</a>`).join('') || '<span style="color:var(--muted);font-size:12px">لا توجد نتائج</span>'}</div>
      </div>
      <div>
        <h3 style="font-size:14px;color:var(--primary);margin-bottom:8px">الأخبار (${fNews.length})</h3>
        <div style="display:flex;flex-direction:column;gap:8px">${fNews.map((x) => `<a href="article.html?id=${x.id}" style="padding:10px 14px;border-radius:10px;background:var(--surface-2);font-weight:700;font-size:13px">${x.titleAr}</a>`).join('') || '<span style="color:var(--muted);font-size:12px">لا توجد نتائج</span>'}</div>
      </div>
    `;
  }

  inp.addEventListener('input', (e) => run(e.target.value));
  run('');
}

/* ==========================================================================
   10. صفحة المفضلة (site/favorites.html) — محفوظة على جهاز الزائر
   ========================================================================== */
function renderFavoritesPublic({ root, teams, matches }) {
  const fav = getFavorites();
  const favTeams = teams.filter((t) => fav.teams.includes(t.id));
  const favMatches = matches.filter((m) => fav.matches.includes(m.id));

  root.innerHTML = `
    <div class="page-header"><div><h1 class="page-title">مفضلتي ★</h1><p class="page-subtitle">الفرق والمباريات المتابعة محفوظة تلقائياً على جهازك</p></div></div>
    <section class="card">
      <div class="card-header"><h3 class="card-title">فرقي المتابعة (${favTeams.length})</h3></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px">
        ${favTeams.map((t) => `
          <a href="team.html?id=${t.id}" class="card card-hover" style="padding:14px;display:flex;align-items:center;gap:12px;background:var(--surface-2)">
            <span class="team-crest" style="background:${t.color}">${t.short}</span>
            <div><strong>${t.nameAr}</strong><div style="font-size:11px;color:var(--muted)">${t.stadiumAr}</div></div>
          </a>
        `).join('') || '<p style="color:var(--muted)">لم تتابع أي فريق بعد — افتح أي فريق واضغط «تابع الفريق».</p>'}
      </div>
    </section>

    <section class="card">
      <div class="card-header"><h3 class="card-title">المباريات المحفوظة (${favMatches.length})</h3></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px">
        ${favMatches.map(matchCardHtml).join('') || '<p style="color:var(--muted)">لا توجد مباريات محفوظة حالياً.</p>'}
      </div>
    </section>
  `;
}

/* ==========================================================================
   11. الصفحات الثابتة (من نحن / اتصل بنا / الخصوصية / الشروط)
   ========================================================================== */
function renderStaticPages({ root }) {
  const tab = new URLSearchParams(window.location.search).get('tab') || 'about';
  root.innerHTML = `
    <section class="card" style="max-width:860px;margin-inline:auto;width:100%">
      <nav class="tabs-nav" id="static-tabs" style="margin-bottom:20px">
        <button type="button" class="tab-btn ${tab === 'about' ? 'active' : ''}" data-tab="about">من نحن</button>
        <button type="button" class="tab-btn ${tab === 'contact' ? 'active' : ''}" data-tab="contact">اتصل بنا</button>
        <button type="button" class="tab-btn ${tab === 'privacy' ? 'active' : ''}" data-tab="privacy">سياسة الخصوصية</button>
        <button type="button" class="tab-btn ${tab === 'terms' ? 'active' : ''}" data-tab="terms">الشروط والأحكام</button>
      </nav>
      <div id="static-body"></div>
    </section>
  `;

  function drawStatic(k) {
    const b = document.getElementById('static-body');
    if (k === 'contact') {
      b.innerHTML = `
        <form id="contact-form" style="display:flex;flex-direction:column;gap:12px">
          <h2 style="font-size:20px;font-weight:800">تواصل مع فريق هزازي سبورت</h2>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
            <input class="input" placeholder="الاسم الكامل" required>
            <input type="email" class="input" placeholder="البريد الإلكتروني" required>
          </div>
          <textarea class="textarea" placeholder="اكتب رسالتك أو استفسارك الإعلاني..." required></textarea>
          <button type="submit" class="btn btn-primary" style="align-self:flex-start">إرسال الرسالة</button>
        </form>`;
      b.querySelector('#contact-form').addEventListener('submit', (e) => {
        e.preventDefault();
        showToast('تم إرسال رسالتك بنجاح ✔', 'سيرد عليك فريق هزازي سبورت قريباً', 'success');
        e.target.reset();
      });
    } else if (k === 'privacy') {
      b.innerHTML = `<h2 style="font-size:20px;font-weight:800;margin-bottom:10px">سياسة الخصوصية</h2><p style="color:var(--muted);line-height:1.9">نحترم خصوصية زوار هزازي سبورت بالكامل، ويتم إخفاء آخر خانة من عناوين IP تلقائياً في التحليلات، كما تُحفظ تفضيلات المفضلة والمظهر محلياً على جهازك فقط.</p>`;
    } else if (k === 'terms') {
      b.innerHTML = `<h2 style="font-size:20px;font-weight:800;margin-bottom:10px">الشروط والأحكام</h2><p style="color:var(--muted);line-height:1.9">جميع الأخبار والإحصائيات والبيانات المعروضة عبر هزازي سبورت مخصصة للاستخدام الرياضي والإعلامي وفق القوانين والأنظمة المعمول بها.</p>`;
    } else {
      b.innerHTML = `<h2 style="font-size:20px;font-weight:800;margin-bottom:10px">عن منصة هزازي سبورت</h2><p style="color:var(--muted);line-height:1.9">منصة رياضية عربية متكاملة تقدم تغطية فورية للمباريات المباشرة، التشكيلات، الإحصائيات المتقدمة، وأحدث أخبار كرة القدم العربية والعالمية بتجربة سريعة ومريحة على الجوال والكمبيوتر.</p>`;
    }
  }

  bindSlidingTabs(document.getElementById('static-tabs'), drawStatic);
  drawStatic(tab);
}

bootSite();
