// HELP Hindi ঘড়ি — প্রতি ১০ মিনিটে সময় দেখে GitHub-কে কাজ চালাতে বলে (ভারতীয় সময়)।
const REPO = 'abirkusum1920-cell/help-hindi';
const JOBS = [
  {key: 'video', wf: 'daily.yml', at: '12:30'},
  {key: 'title', wf: 'insights.yml', at: '09:00', inputs: {what: 'titles'}},
  {key: 'week', wf: 'insights.yml', at: '09:30', inputs: {what: 'weekly'}, day: 0},
  {key: 'c0010', wf: 'comments.yml', at: '00:10'},
  {key: 'c0310', wf: 'comments.yml', at: '03:10'},
  {key: 'c0610', wf: 'comments.yml', at: '06:10'},
  {key: 'c0910', wf: 'comments.yml', at: '09:10'},
  {key: 'c1210', wf: 'comments.yml', at: '12:10'},
  {key: 'c1510', wf: 'comments.yml', at: '15:10'},
  {key: 'c1910', wf: 'comments.yml', at: '19:10'},
  {key: 'c2110', wf: 'comments.yml', at: '21:10'},
];

function tick() {
  const p = PropertiesService.getScriptProperties();
  const now = new Date();
  const ymd = Utilities.formatDate(now, 'Asia/Kolkata', 'yyyy-MM-dd');
  const hm = Utilities.formatDate(now, 'Asia/Kolkata', 'HH:mm').split(':');
  const mins = Number(hm[0]) * 60 + Number(hm[1]);
  const dow = Number(Utilities.formatDate(now, 'Asia/Kolkata', 'u')) % 7; // রবিবার = 0
  JOBS.forEach(function (j) {
    if (j.day !== undefined && j.day !== dow) return;
    const a = j.at.split(':');
    const start = Number(a[0]) * 60 + Number(a[1]);
    if (mins < start || mins > start + 90) return;
    const k = 'done_' + j.key;
    if (p.getProperty(k) === ymd) return;
    if (run_(j.wf, j.inputs)) p.setProperty(k, ymd);
  });
}

function run_(wf, inputs) {
  const p = PropertiesService.getScriptProperties();
  const r = UrlFetchApp.fetch('https://api.github.com/repos/' + REPO + '/actions/workflows/' + wf + '/dispatches', {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    headers: {Authorization: 'Bearer ' + p.getProperty('GH_TOKEN'), Accept: 'application/vnd.github+json'},
    payload: JSON.stringify({ref: 'main', inputs: inputs || {}})});
  const ok = r.getResponseCode() === 204;
  if (!ok) {
    const k = 'mail_' + Utilities.formatDate(new Date(), 'Asia/Kolkata', 'yyyy-MM-dd');
    if (!p.getProperty(k)) {  // দিনে একবারই ইমেইল
      MailApp.sendEmail(Session.getEffectiveUser().getEmail(), '⚠️ HELP Hindi ঘড়ি: GitHub কাজ চালাতে পারেনি',
        wf + ' চালানো যায়নি (' + r.getResponseCode() + '): ' + r.getContentText().slice(0, 200));
      p.setProperty(k, '1');
    }
  }
  return ok;
}

function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('tick').timeBased().everyMinutes(10).create();
  const ok = run_('comments.yml', {});
  Logger.log(ok ? '✅ ঘড়ি চালু — GitHub-এর সঙ্গে যোগাযোগ ঠিক আছে' : '❌ GitHub চাবি কাজ করছে না — GH_TOKEN দেখুন');
}
