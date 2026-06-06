export const meta = {
  name: 'fix-critical-audit-issues',
  description: 'Fix all CRITICAL+HIGH issues found in audit: backend(3) + frontend(4) + extension(4)',
  phases: [
    { title: 'Backend Fix', detail: 'decode_access_token + UUID mock user + interviews bypass' },
    { title: 'Frontend Fix', detail: 'Application interface + mark-read + date filter + id types' },
    { title: 'Extension Fix', detail: 'Platform IDs + apply_result fields + icons + dependency' },
    { title: 'Global Verify', detail: 'Secondary verification of all fixes' },
  ],
}

// ============================================================
// Phase 1: Backend Fixes
// ============================================================
phase('Backend Fix')

const backendFix = await parallel([
  // Fix 1: Add decode_access_token to auth.py
  () => agent(`
CRITICAL FIX: Add decode_access_token function to auth.py.

## Task
Read e:/AIProject/backend/src/api/deps/auth.py to understand the existing JWT implementation (uses python-jose, has create_access_token).

Add this function at the end of the file (after get_current_user):

def decode_access_token(token: str) -> dict | None:
    """Decode JWT access token, return payload or None.

    For WebSocket auth and other non-HTTP contexts.
    Unlike get_current_user, does NOT raise HTTPException.
    """
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        return payload
    except JWTError:
        return None

Requirements:
- Use already imported jwt (from jose import JWTError, jwt)
- Use already imported settings
- Chinese docstring if preferred
- Add type import: from typing import Union (or use Python 3.10+ dict | None)

Then verify websocket.py's import of decode_access_token will work.
Read e:/AIProject/backend/src/api/websocket.py line 30 to confirm.
`, { label: 'fix-decode-token', phase: 'Backend Fix' }),

  // Fix 2: Fix mock user UUID + interviews Service bypass
  () => agent(`
CRITICAL FIX: Two related fixes.

## Fix A: auth.py mock user id
Read e:/AIProject/backend/src/api/routes/auth.py

Find the mock_user dict in both register and login endpoints.
Change "id": 1 to "id": str(uuid.uuid4())
Ensure "import uuid" is at the top of the file.

## Fix B: interviews.py should use Service not raw ORM
Read e:/AIProject/backend/src/api/routes/interviews.py

The get_interview and update_interview endpoints directly use select(Interview) and update(Interview) bypassing InterviewService.

Fix:
1. First read e:/AIProject/backend/src/application/services/interview_service.py
2. Check if get_interview(interview_id, user_id) and update_interview(interview_id, user_id, updates) methods exist
3. If not, add them to InterviewService:
   - get_interview: SELECT Interview WHERE id=id AND user_id=user_id, return Interview or None
   - update_interview: UPDATE Interview SET ... WHERE id=id AND user_id=user_id, return updated Interview or None
4. Modify interviews.py routes to call service methods instead of raw ORM
5. Remove the raw ORM imports (select, update, Interview) from routes/interviews.py

IMPORTANT: Read files first, then Edit. Keep all existing functionality working.
`, { label: 'fix-auth-interviews', phase: 'Backend Fix' }),
])

log('Backend Fix: ' + backendFix.filter(Boolean).length + ' agents done')

// ============================================================
// Phase 2: Frontend Fixes
// ============================================================
phase('Frontend Fix')

const frontendFix = await parallel([
  // Fix 3: Application/Interview id types
  () => agent(`
CRITICAL FIX: Fix TypeScript id types in frontend pages.

## Fix A: applications/page.tsx
Read e:/AIProject/frontend/app/applications/page.tsx

1. Find the Application interface definition. Change id from number to string.
2. The backend _app_to_dict returns: id (UUID string), user_id, job_id, resume_id, status, mode, platform_response, error_message, retry_count, max_retries, applied_at, created_at, updated_at
3. The backend does NOT return job_title, company, platform, resume_name in _app_to_dict.
   - Mark these as optional: job_title?: string, company?: string, platform?: string, resume_name?: string
   - Or remove them and handle the display differently
4. Fix all references to application.id treating it as string

## Fix B: interviews/page.tsx
Read e:/AIProject/frontend/app/interviews/page.tsx

1. Find the Interview interface. Change id from number to string.
2. Fix all references to interview.id treating it as string.

IMPORTANT: Read files first, then Edit. Do not rewrite entire files.
`, { label: 'fix-frontend-types', phase: 'Frontend Fix' }),

  // Fix 4: mark-read body + interviews date params
  () => agent(`
CRITICAL FIX: Fix API parameter mismatches.

## Fix A: messages/page.tsx mark-read
Read e:/AIProject/frontend/app/messages/page.tsx

Find the mark-read API call. Currently sends { platform, peer_id }.
Backend MarkReadRequest expects { message_ids: list[string] } (UUID strings).

Fix approach:
1. Find where mark-read is called (around line 366-372)
2. Instead of platform/peer_id, collect the IDs of unread messages from current chat
3. Send: api.post("/messages/mark-read", { message_ids: unreadIds })
4. unreadIds = current chat messages filtered by is_read===false, mapped to their id

## Fix B: interviews/page.tsx date filter
Read e:/AIProject/frontend/app/interviews/page.tsx

Find the GET /interviews API call (around line 879).
Currently sends { date: selectedDate }.
Backend expects from_date and to_date (datetime query params).

Fix:
- If selectedDate exists, send: { from_date: selectedDate + "T00:00:00", to_date: selectedDate + "T23:59:59" }
- If selectedDate is null/undefined, don't send date params at all

IMPORTANT: Read files first, then Edit.
`, { label: 'fix-frontend-api', phase: 'Frontend Fix' }),
])

log('Frontend Fix: ' + frontendFix.filter(Boolean).length + ' agents done')

// ============================================================
// Phase 3: Extension Fixes
// ============================================================
phase('Extension Fix')

const extensionFix = await parallel([
  // Fix 5: Unify platform identifiers
  () => agent(`
CRITICAL FIX: Unify platform identifiers across extension files.

## Problem
content.ts Platform type uses "boss" | "zhilian"
background.ts getPlatformDomain uses "zhipin" | "zhaopin"
These don't match! "boss" lookup fails in getPlatformDomain.

## Fix
Read e:/AIProject/extension/entrypoints/background.ts
Find getPlatformDomain function and change its keys to match content.ts:
- Change "zhipin" to "boss"
- Change "zhaopin" to "zhilian"
- Keep "51job", "lagou", "shixiseng" as-is

Read e:/AIProject/extension/entrypoints/content.ts
Find PLATFORM_CONFIG or detectPlatform - verify the platform identifiers being sent.
Ensure platform value passed to background matches getPlatformDomain keys.

The unified standard is: boss, zhilian, 51job, lagou, shixiseng

IMPORTANT: Read files first. Make minimal edits.
`, { label: 'fix-platform-ids', phase: 'Extension Fix' }),

  // Fix 6: apply_result + icons + dependency
  () => agent(`
CRITICAL FIX: Three extension fixes.

## Fix A: apply_result message fields
Read both files:
- e:/AIProject/extension/entrypoints/background.ts (ContentMessage type)
- e:/AIProject/extension/entrypoints/content.ts (where apply_result is sent)

background.ts expects apply_result: {application_id, status, platform_response}
content.ts sends: {success, error, job_url} - COMPLETELY DIFFERENT FIELDS

Fix content.ts to send the correct fields:
- application_id: generate a UUID-like string
- status: "success" if success else "failed"
- platform_response: success ? "OK" : error

Also fix background.ts's ContentMessage type if needed.

## Fix B: Extension icons
Create directory: e:/AIProject/extension/icons/
Create a simple SVG icon: e:/AIProject/extension/icons/icon.svg
Content: A simple colored circle with "JH" text (SVG format).

Then modify e:/AIProject/extension/wxt.config.ts:
- Remove references to icons/16.png, icons/48.png, icons/128.png
- Add icons/icon.svg reference

Also fix background.ts chrome.notifications.create iconUrl to use the SVG.

## Fix C: Add npm dependency
Read e:/AIProject/extension/package.json
Add to devDependencies: "@wxt-dev/module-react": "^1.0.0"
(or just "@wxt-dev/module-react": "latest")

IMPORTANT: Read files first. Create SVG icon with Write tool.
`, { label: 'fix-extension-rest', phase: 'Extension Fix' }),
])

log('Extension Fix: ' + extensionFix.filter(Boolean).length + ' agents done')

// ============================================================
// Phase 4: Global Verify
// ============================================================
phase('Global Verify')

const verify = await agent(`
You are QA Lead. All 6 fix agents have completed. Perform secondary verification.

## Verification Checklist

Read each file and verify the fix is correct:

### Backend
1. auth.py - decode_access_token function exists with correct signature (dict | None return)
2. websocket.py - import of decode_access_token will not error
3. auth.py routes - mock_user id is UUID string, not int
4. interviews.py routes - uses service methods, not raw ORM
5. interview_service.py - has get_interview and update_interview methods

### Frontend
6. applications/page.tsx - Application.id is string type
7. interviews/page.tsx - Interview.id is string type
8. messages/page.tsx - mark-read sends {message_ids: [...]} not {platform, peer_id}
9. interviews/page.tsx - date filter uses from_date/to_date not date

### Extension
10. background.ts - getPlatformDomain keys match content.ts platform values
11. content.ts - apply_result sends {application_id, status, platform_response}
12. icons/ directory has icon.svg
13. package.json has @wxt-dev/module-react
14. wxt.config.ts icon refs are correct

### Final
15. Read main.py - all imports correct

## Output
For each item: PASS or FAIL
If FAIL, describe the remaining issue and fix it with Edit immediately.

## Final Score
Runnability: X/100
`, { label: 'final-verify', phase: 'Global Verify' })

log('All fixes and verification complete')
log(verify)

return {
  backendFix: backendFix.filter(Boolean).length,
  frontendFix: frontendFix.filter(Boolean).length,
  extensionFix: extensionFix.filter(Boolean).length,
  verify: verify ? 'completed' : 'skipped',
}
