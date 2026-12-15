/**
 * Yang's Painting House용 Apps Script (재운 님 구글 계정에서 실행)
 *
 * 1) 사진 저장: GitHub Actions가 새 그림 사진을 보내면 "엄마그림" 폴더에 새 파일로 저장합니다.
 *    같은 이름의 파일이 이미 있으면 다시 저장하지 않습니다.
 * 2) 댓글: 홈페이지에서 이름과 댓글을 받아 "엄마그림" 폴더 안 구글 시트에 모읍니다.
 *    댓글 지우기는 ADMIN_KEY 를 아는 기기(재운 님 휴대폰)에서만 됩니다.
 *
 * 설정 방법은 저장소 README의 "구글 드라이브에 사진 저장", "댓글" 부분을 보세요.
 * 이 코드를 고친 뒤에는 배포 → 배포 관리 → 수정(연필) → 버전: 새 버전 → 배포 를 눌러야 반영돼요.
 */

// ① 아무도 모를 비밀번호로 바꾸세요. GitHub 비밀값 GDRIVE_UPLOAD_KEY 에도 똑같이 넣습니다.
const UPLOAD_KEY = '여기에-비밀번호를-넣으세요';

// ② 댓글 지우기용 비밀번호. ①과 다른 것으로 정하고, 재운 님 휴대폰 앱 설정에만 넣으세요.
const ADMIN_KEY = '여기에-댓글-관리-비밀번호를-넣으세요';

// ③ 저장할 폴더 이름 (내 드라이브 맨 위에 있는 폴더)
const FOLDER_NAME = '엄마그림';

function doPost(e) {
  let body;
  try {
    body = JSON.parse(e.postData.contents);
  } catch (err) {
    return reply_({ ok: false, error: 'bad-json' });
  }
  if (body.action === 'comment') return addComment_(body);
  if (body.action === 'deleteComment') return deleteComment_(body);
  if (!UPLOAD_KEY || UPLOAD_KEY.indexOf('여기에') === 0 || body.key !== UPLOAD_KEY) {
    return reply_({ ok: false, error: 'key' });
  }
  const folder = getFolder_();
  const results = [];
  (body.files || []).forEach(function (f) {
    if (folder.getFilesByName(f.name).hasNext()) {
      results.push({ name: f.name, skipped: true });
      return;
    }
    const blob = Utilities.newBlob(Utilities.base64Decode(f.data), f.mimeType || 'image/jpeg', f.name);
    const file = folder.createFile(blob);
    if (f.description) file.setDescription(f.description);
    results.push({ name: f.name, saved: true });
  });
  return reply_({ ok: true, results: results });
}

// ---------- 댓글 ----------
const SHEET_TITLE = "Yang's Painting House 댓글";
const ENTRY_RE = /^\d{4}-\d{2}-\d{2}-[a-z0-9]{2,8}$/;

function doGet(e) {
  const p = (e && e.parameter) || {};
  if (p.action === 'comments') {
    if (!ENTRY_RE.test(p.entry || '')) return reply_({ ok: false, error: 'entry' });
    const list = rows_().filter(function (r) { return r.entry === p.entry; })
      .map(function (r) { return { id: r.id, name: r.name, text: r.text, at: r.at }; });
    return reply_({ ok: true, comments: list });
  }
  if (p.action === 'counts') {
    const counts = {};
    rows_().forEach(function (r) { counts[r.entry] = (counts[r.entry] || 0) + 1; });
    return reply_({ ok: true, counts: counts });
  }
  return reply_({ ok: true, hello: "Yang's Painting House" });
}

function clean_(s, max) {
  return String(s == null ? '' : s).replace(/[\u0000-\u0009\u000B-\u001F\u007F]/g, '').trim().slice(0, max + 1);
}

function addComment_(b) {
  if (b.website) return reply_({ ok: true, comment: null });           // 로봇이 채우는 숨은 칸
  const entry = String(b.entry || '');
  const name = clean_(b.name, 20);
  const text = clean_(b.text, 500);
  if (!ENTRY_RE.test(entry)) return reply_({ ok: false, error: 'entry' });
  if (!name || name.length > 20) return reply_({ ok: false, error: 'name' });
  if (!text || text.length > 500) return reply_({ ok: false, error: 'text' });
  if (/(https?:\/\/|www\.)/i.test(name + ' ' + text)) return reply_({ ok: false, error: 'link' });

  const cache = CacheService.getScriptCache();
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const recent = Number(cache.get('recent') || 0);                   // 10분에 30개까지
    if (recent >= 30) return reply_({ ok: false, error: 'busy' });
    const dupKey = 'dup:' + Utilities.base64EncodeWebSafe(
      Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, entry + '|' + name + '|' + text, Utilities.Charset.UTF_8));
    if (cache.get(dupKey)) return reply_({ ok: false, error: 'dup' });
    const sheet = sheet_();
    if (sheet.getLastRow() > 20000) return reply_({ ok: false, error: 'full' });
    const id = Utilities.getUuid().slice(0, 8);
    const at = Utilities.formatDate(new Date(), 'Asia/Seoul', "yyyy-MM-dd'T'HH:mm:ss'+09:00'");
    // 시트에서 수식으로 읽히지 않게 글 앞에 ' 를 붙여 저장
    sheet.appendRow([id, entry, "'" + name, "'" + text, at, '']);
    cache.put('recent', String(recent + 1), 600);
    cache.put(dupKey, '1', 3600);
    return reply_({ ok: true, comment: { id: id, name: name, text: text, at: at } });
  } finally {
    lock.releaseLock();
  }
}

function deleteComment_(b) {
  if (!ADMIN_KEY || ADMIN_KEY.indexOf('여기에') === 0 || b.key !== ADMIN_KEY) return reply_({ ok: false, error: 'key' });
  const sheet = sheet_();
  const values = sheet.getDataRange().getValues();
  for (let i = 1; i < values.length; i++) {
    if (values[i][0] === b.id) {
      sheet.getRange(i + 1, 6).setValue('지움');
      return reply_({ ok: true });
    }
  }
  return reply_({ ok: false, error: 'not-found' });
}

function rows_() {
  const values = sheet_().getDataRange().getValues();
  const out = [];
  for (let i = 1; i < values.length; i++) {
    const v = values[i];
    if (!v[0] || v[5]) continue;
    out.push({ id: String(v[0]), entry: String(v[1]), name: String(v[2]), text: String(v[3]), at: String(v[4]) });
  }
  return out;
}

function sheet_() {
  const props = PropertiesService.getScriptProperties();
  let id = props.getProperty('COMMENT_SHEET_ID');
  let ss = null;
  if (id) { try { ss = SpreadsheetApp.openById(id); } catch (err) { ss = null; } }
  if (!ss) {
    ss = SpreadsheetApp.create(SHEET_TITLE);
    DriveApp.getFileById(ss.getId()).moveTo(getFolder_());
    const sh = ss.getSheets()[0];
    sh.setName('댓글');
    sh.appendRow(['댓글번호', '그림', '이름', '댓글', '남긴 때', '지움']);
    sh.setFrozenRows(1);
    props.setProperty('COMMENT_SHEET_ID', ss.getId());
  }
  return ss.getSheets()[0];
}

function getFolder_() {
  const it = DriveApp.getRootFolder().getFoldersByName(FOLDER_NAME);
  return it.hasNext() ? it.next() : DriveApp.createFolder(FOLDER_NAME);
}

function reply_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

/** 처음 한 번 실행해서 드라이브 권한을 허용하고, 폴더를 찾는지 확인합니다. */
function 확인하기() {
  Logger.log('저장할 폴더: ' + getFolder_().getUrl());
  Logger.log('댓글 시트: ' + sheet_().getParent().getUrl());
}
