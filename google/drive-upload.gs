/**
 * 그림 일기 → 구글 드라이브 "엄마그림" 폴더 저장용 Apps Script
 *
 * GitHub Actions가 새 그림 사진을 이 스크립트로 보내면,
 * 재운 님 구글 드라이브의 "엄마그림" 폴더에 새 파일로 저장합니다.
 * 같은 이름의 파일이 이미 있으면 다시 저장하지 않습니다.
 *
 * 설정 방법은 저장소 README의 "구글 드라이브에 사진 저장" 부분을 보세요.
 */

// ① 아무도 모를 비밀번호로 바꾸세요. GitHub 비밀값 GDRIVE_UPLOAD_KEY 에도 똑같이 넣습니다.
const UPLOAD_KEY = '여기에-비밀번호를-넣으세요';

// ② 저장할 폴더 이름 (내 드라이브 맨 위에 있는 폴더)
const FOLDER_NAME = '엄마그림';

function doPost(e) {
  let body;
  try {
    body = JSON.parse(e.postData.contents);
  } catch (err) {
    return reply_({ ok: false, error: 'bad-json' });
  }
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
}
