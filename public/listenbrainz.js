// ListenBrainz version of the Last.fm receipt page.
// Public API, no key needed: https://listenbrainz.readthedocs.io/en/latest/users/api/
// Stats are computed daily by ListenBrainz over calendar periods, so "LAST WEEK"
// is the previous full week, "THIS MONTH" is the current month so far, etc.

const LB_API = 'https://api.listenbrainz.org/1';
const TRACK_COUNT = 10;

const dateOptions = {
  weekday: 'long',
  year: 'numeric',
  month: 'long',
  day: 'numeric',
};

const RANGES = {
  this_week: { num: 1, label: 'THIS WEEK' },
  week: { num: 2, label: 'LAST WEEK' },
  this_month: { num: 3, label: 'THIS MONTH' },
  month: { num: 4, label: 'LAST MONTH' },
  quarter: { num: 5, label: 'LAST QUARTER' },
  half_yearly: { num: 6, label: 'LAST 6 MONTHS' },
  this_year: { num: 7, label: 'THIS YEAR' },
  year: { num: 8, label: 'LAST YEAR' },
  all_time: { num: 9, label: 'ALL TIME' },
};

const receiptTemplate = Handlebars.compile(
  document.getElementById('receipt-template').innerHTML
);
const receiptEl = document.getElementById('receipt');
const errorEl = document.getElementById('error-message');
const optionsEl = document.getElementById('options');

let currentUser = null;
let currentRange = null;

function show(el) {
  el.classList.remove('hidden');
}
function hide(el) {
  el.classList.add('hidden');
}
function showError(msg) {
  errorEl.textContent = msg;
  show(errorEl);
}

function hiddenClone(element) {
  const clone = element.cloneNode(true);
  clone.style.position = 'relative';
  clone.style.top = window.innerHeight + 'px';
  clone.style.left = 0;
  document.body.appendChild(clone);
  return clone;
}

function formatTrackLength(totalSeconds) {
  const m = Math.floor(totalSeconds / 60);
  const s = totalSeconds % 60;
  return m + ':' + (s < 10 ? '0' : '') + s;
}

function formatTotal(totalSeconds) {
  const days = Math.floor(totalSeconds / 86400);
  const hours = Math.floor((totalSeconds % 86400) / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = (n) => (n < 10 ? '0' : '') + n;
  return (
    (days > 0 ? days + ':' + pad(hours) : hours) +
    ':' +
    pad(minutes) +
    ':' +
    pad(seconds)
  );
}

async function getJson(url) {
  const res = await fetch(url);
  if (res.status === 204) return null; // stats not computed yet
  if (!res.ok) {
    const err = new Error('HTTP ' + res.status);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

// Track lengths in seconds, keyed by recording MBID. Recordings without an
// MBID or a known length are left out.
async function fetchLengths(mbids) {
  if (mbids.length === 0) return {};
  try {
    const data = await getJson(
      LB_API + '/metadata/recording/?recording_mbids=' + mbids.join(',')
    );
    const lengths = {};
    for (const mbid in data || {}) {
      const ms = data[mbid] && data[mbid].recording && data[mbid].recording.length;
      if (ms) lengths[mbid] = Math.round(ms / 1000);
    }
    return lengths;
  } catch (e) {
    return {};
  }
}

async function retrieveTracks(user, range) {
  currentRange = range;
  hide(errorEl);

  let stats;
  try {
    stats = await getJson(
      LB_API +
        '/stats/user/' +
        encodeURIComponent(user) +
        '/recordings?range=' +
        range +
        '&count=' +
        TRACK_COUNT
    );
  } catch (e) {
    hide(receiptEl);
    showError('Could not load stats from ListenBrainz. Please try again later.');
    return;
  }
  if (currentRange !== range || currentUser !== user) return; // superseded

  const recordings = (stats && stats.payload && stats.payload.recordings) || [];
  if (recordings.length === 0) {
    hide(receiptEl);
    showError(
      'ListenBrainz has no stats for this period yet. Stats are updated daily; try another period.'
    );
    return;
  }

  const lengths = await fetchLengths(
    recordings.map((r) => r.recording_mbid).filter(Boolean)
  );
  if (currentRange !== range || currentUser !== user) return;

  let totalPlays = 0;
  let totalTime = 0;
  const tracks = recordings.map((r) => {
    const plays = r.listen_count || 0;
    const length = r.recording_mbid ? lengths[r.recording_mbid] : undefined;
    totalPlays += plays;
    if (length) totalTime += plays * length;
    return {
      playcount: plays,
      name: (r.track_name || '').toUpperCase(),
      artist: { name: (r.artist_name || '').toUpperCase() },
      duration: length ? formatTrackLength(length) : '-:--',
    };
  });

  receiptEl.innerHTML = receiptTemplate({
    tracks: tracks,
    totalPlays: totalPlays,
    totalTime: formatTotal(totalTime),
    time: new Date().toLocaleDateString('en-US', dateOptions).toUpperCase(),
    num: RANGES[range].num,
    name: user.toUpperCase(),
    period: RANGES[range].label,
  });
  show(receiptEl);

  document.getElementById('download').addEventListener('click', function () {
    const receipt = document.querySelector('.receiptContainer');
    window.scrollTo(0, 0);
    const clone = hiddenClone(receipt);
    html2canvas(clone, { scrollY: -window.scrollY, useCORS: true }).then(
      (canvas) => {
        document.body.removeChild(clone);
        const link = document.createElement('a');
        link.href = canvas.toDataURL('image/png', 1.0);
        link.download = 'receiptify-' + user + '-' + range + '.png';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
      }
    );
  });
}

Object.keys(RANGES).forEach(function (range) {
  document.getElementById('range-' + range).addEventListener('click', function () {
    if (currentUser) retrieveTracks(currentUser, range);
  });
});

document.getElementById('user-search').addEventListener('submit', async function (e) {
  e.preventDefault();
  const username = new FormData(this).get('username').trim();
  hide(errorEl);
  hide(receiptEl);
  hide(optionsEl);
  currentUser = null;
  if (!username) return;

  try {
    await getJson(
      LB_API + '/user/' + encodeURIComponent(username) + '/listen-count'
    );
  } catch (err) {
    showError(
      err.status === 404
        ? 'Sorry, that ListenBrainz username does not exist. Please try again!'
        : 'Could not reach ListenBrainz. Please try again later.'
    );
    return;
  }

  currentUser = username;
  show(optionsEl);
  try {
    localStorage.setItem('lb-username', username);
  } catch (_) {}
});

try {
  const saved = localStorage.getItem('lb-username');
  if (saved) document.getElementById('username').value = saved;
} catch (_) {}
