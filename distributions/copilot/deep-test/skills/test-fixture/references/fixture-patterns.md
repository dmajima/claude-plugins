<!-- TEST-FIXTURE-PATTERNS-SENTINEL-v1 -->
# test-fixture パターン集（認証 / モック / シード / base）

`test-fixture` が生成 / 拡充するフィクスチャの実装パターンと最小コード例。SKILL.md・`fixture-procedures.md` 6 章から参照。
実行規約・fixtures.yaml スキーマ・書き込み境界の SSOT は `${PACKAGE_DIR}/references/playwright-test.md`。本書はその**パターン別の適用例**を補完する（`playwright.config.ts` の骨子は playwright-test.md 2.1 を正とし、本書は fixture コード側を主に示す。規範本文は複製しない）。

- 各コード例は**最小の骨子**であり、対象の技術スタック（`analysis.yaml` の `architecture.frameworks`）に合わせて調整する
- 認証情報の実値は**ハードコードしない**（テスト専用の環境変数）。storageState の保存先と扱いは playwright-test.md 3.1
- 既存基盤の拡充時は既存の書式・命名を尊重し、不足分のみ非破壊で追加する
- 生成した各フィクスチャは `fixtures.yaml` の 1 エントリ（`type` / `name` / `provides` / `artifact` / `status` / `confidence`）として記録する

---

## 1. 認証（type: auth / storageState）

`analysis.yaml` の `entry_points[].auth`・`attack_surface_summary` を材料に、ログインを 1 度だけ実行して storageState を保存し、本体プロジェクトで再利用する。各テストで再ログインしない。

### 1.1 auth-state.ts（ログイン状態の置き場）

保存先を 1 か所で決め、setup・teardown・`playwright.config.ts` から読む。`sample-web-app`（2 か所）は対象の slug に置き換える。

```ts
// tests/auth-state.ts
import { existsSync, realpathSync } from 'node:fs';
import path from 'node:path';

// SUT の Git のルート。このファイルからの相対で書く（モノレポなら '../../..' など）
const repository = path.resolve(__dirname, '..');
// 作業 ID。テストを実行する側が渡す。並行する作業のログイン状態を混ぜないために使う
const task = process.env.DEEP_TEST_TASK || 'manual';
if (task.startsWith('.') || task !== path.basename(task)) throw new Error('DEEP_TEST_TASK には作業 ID を指定してください');

const place = path.join(repository, '.agent/.local/plugins/deep-test');
export const authDir = path.join(place, 'auth/sample-web-app', task);
export const authFile = (role: string) => path.join(authDir, `${role}.json`);
// 実行の生の出力。入力したパスワードが入り得るので、ログイン状態と同じに扱う
export const rawDir = path.join(place, 'raw/sample-web-app', task, 'output');

// 置き場までの経路にリンクがあれば止まる。リポジトリの外に書かず、外のファイルを消さないために、書く前と消す前に呼ぶ
export function assertInside(target: string) {
  let at = target;
  while (!existsSync(at)) at = path.dirname(at);
  if (path.relative(realpathSync(repository), realpathSync(at)) !== path.relative(repository, at)) throw new Error('ログイン状態の置き場が、リンクを通っています');
}
```

- 絶対パスにする。相対パスの `storageState` は、テストを起動した作業ディレクトリからの相対として読まれる（playwright-test.md 2.1）
- ES モジュールのプロジェクト（`package.json` の `type` が `module`）では、`__dirname` の代わりに `import.meta.dirname` を使う

### 1.2 auth.setup.ts（ログイン → storageState 保存）

認証画面がある場合の参考実装。対象のラベルとログイン完了条件に置き換える。生成時はログインせず、認証情報も探さない。実行時には本人が用意した許可済みのテスト用実行環境を使う。準備できなければ認証に依存する操作だけを未実施とし、理由を記録する。未設定のまま誤って setup が起動してもログイン前に停止する。

```ts
// tests/auth.setup.ts
import { mkdir } from 'node:fs/promises';
import { test as setup, expect } from '@playwright/test';
import { assertInside, authDir, authFile } from './auth-state';

setup('authenticate', async ({ page }) => {
  // 利用者本人が許可されたテスト用実行環境に用意した変数だけを参照する
  const user = process.env.E2E_USER;
  const pass = process.env.E2E_PASS;
  if (!user || !pass) throw new Error('E2E_USER / E2E_PASS が未設定です');
  assertInside(authDir);

  await page.goto('/login');
  await page.getByLabel('ユーザー名').fill(user);
  await page.getByLabel('パスワード').fill(pass);
  await page.getByRole('button', { name: 'ログイン' }).click();
  await expect(page).toHaveURL(/dashboard/);

  // セッションのトークンを含むので、ほかの利用者が読めないフォルダに置く
  await mkdir(authDir, { recursive: true, mode: 0o700 });
  await page.context().storageState({ path: authFile('user') });
});
```

- `playwright.config.ts` の `projects` で setup プロジェクトと本体プロジェクトを分け、本体側 `use.storageState: authFile('user')` で再利用する（骨子は playwright-test.md 2.1）
- ロール別（admin / general 等）に storageState を分割する場合は、`entry_points[].auth` / `attack_surface_summary` からロールを決め、`authFile('admin')` のようにロールごとのファイルに分ける

### 1.3 auth.teardown.ts（使い終わったログイン状態の削除）

`playwright.config.ts` で setup プロジェクトの `teardown` に指定し、ログイン状態を使うテストが全て終わった後に消す。

```ts
// tests/auth.teardown.ts
import { rm } from 'node:fs/promises';
import { test as teardown } from '@playwright/test';
import { assertInside, authDir } from './auth-state';

teardown('ログイン状態を消す', async () => {
  assertInside(authDir);
  await rm(authDir, { recursive: true, force: true });
});
```

- 消すのは、今の作業 ID の置き場だけにする。ほかの作業のログイン状態や、`auth/` 全体を消さない
- 途中で止まって残った分の扱いは playwright-test.md 2.2

### 1.4 Cookie とトークンの確かめ方（値を誤りの文に出さない）

`expect` に渡した値は、不合格のときに、誤りの文へそのまま出る。証跡・実績・報告書まで届くので、Cookie・トークン・パスワードは、値を渡さず、名前・属性・真偽だけを取り出して比べる。

```ts
// tests/session.spec.ts
import { test, expect } from '@playwright/test';

test('セッションの Cookie に、必要な属性が付く', async ({ context }) => {
  // Cookie を丸ごと渡すと、値も出る。名前と属性だけにする
  const flags = (await context.cookies()).map(({ name, secure, httpOnly, sameSite }) => ({ name, secure, httpOnly, sameSite }));
  expect(flags).toContainEqual(expect.objectContaining({ name: 'session', secure: true, httpOnly: true }));
});

test('ログインし直すと、セッション ID が変わる', async ({ request }) => {
  const login = async () => {
    // 項目の名前は、対象のログインのフォームに合わせる
    const response = await request.post('/login', { form: { u: process.env.E2E_USER!, p: process.env.E2E_PASS! }, maxRedirects: 0 });
    return response.headers()['set-cookie'] ?? '';
  };
  const [before, after] = [await login(), await login()];
  // ヘッダーと ID は、比べた結果だけを渡す
  expect(/;\s*HttpOnly/i.test(after), 'Set-Cookie に HttpOnly が付く').toBe(true);
  expect(before.split(';')[0] !== after.split(';')[0], 'セッション ID が変わる').toBe(true);
});
```

| 確かめること | 値が出る書き方 | 書き方 |
|---|---|---|
| Cookie の属性 | `expect(cookie).toEqual(expect.objectContaining({ secure: true }))` | 名前と属性だけを取り出してから比べる |
| `Set-Cookie` の属性 | `expect(header).toContain('Secure')` | `expect(/;\s*Secure/i.test(header), 'Secure が付く').toBe(true)` |
| ID が変わる・トークンが消える | `expect(after).not.toBe(before)`、`expect(token).toBeNull()` | `expect(after !== before, '…').toBe(true)` のように、比べた結果を渡す |
| 入力欄・URL | `toHaveValue(process.env.E2E_PASS)`、パスワードの入る URL の照合 | 空でないことだけ、`pathname` だけを比べる |
| 件名・`expect` の説明・投げる誤り・飛ばす理由 | 値を埋め込む | 変数の名前（`E2E_PASS` など）を書く |

- 実走の入口は、知っている値（環境変数・設定ファイルが読む `.env`・ログイン状態）と、形で分かる値を伏せるが、全ては見分けられない。書き方で防ぐ

## 2. モック（type: mock / route.fulfill）

`analysis.yaml` の `dependency_summary.external_dependencies[]`（`kind: http | thirdparty` 等）を材料に、外部 API・決済・メール・キューを `route.fulfill` で差し替える `test.extend` を生成する。

### 2.1 payment.fixture.ts（外部 API を成功 / 失敗で差し替え）

決済先をモックで差し替える参考実装。対象 API のパスと応答形式に合わせる。

```ts
// tests/fixtures/payment.fixture.ts
import { test as base } from '@playwright/test';

type PaymentFixtures = {
  mockPaymentApi: (outcome: 'success' | 'failure') => Promise<void>;
};

export const test = base.extend<PaymentFixtures>({
  mockPaymentApi: async ({ context }, use) => {
    await use(async (outcome) => {
      await context.route('**/api/payment', async (route) => {
        // 成功 / 失敗 / タイムアウト等の応答バリエーションを差し替え可能にする
        await route.fulfill({
          status: outcome === 'success' ? 200 : 502,
          contentType: 'application/json',
          body: JSON.stringify({ result: outcome }),
        });
      });
    });
  },
});
```

- モック対象は外部依存 ID（`source_refs` に `EXT-...` を記録）で選定する
- 成功だけでなく失敗・タイムアウトを差し替えられる形にし、外部異常時の自システム挙動を検証可能にする
- `context.route` は同一 context 内の全 page に適用、`page.route` は単一 page に適用。用途に応じて選ぶ

## 3. シード（type: seed / globalSetup）

テスト前提データの投入・クリーンアップを `globalSetup` / seed スクリプト / seed フィクスチャで用意する。投入とクリーンアップは必ずセットで設計し、共有環境の状態汚染を防ぐ。

### 3.1 orders.seed.ts（前提データ投入・クリーンアップ）

専用テスト環境の参考実装。対象 API と後片付けの方法を確認してから設計する。

```ts
// tests/seed/orders.seed.ts
import { test as base } from '@playwright/test';

type SeedFixtures = { seedOrders: string[] };

export const test = base.extend<SeedFixtures>({
  seedOrders: async ({ request }, use) => {
    // 投入（実 API / シード用エンドポイント経由。認証情報はハードコードしない）
    const created: string[] = [];
    try {
      for (let i = 0; i < 10; i++) {
        const res = await request.post('/api/test/orders', { data: { seq: i } });
        const id = res.ok() && (await res.json()).id;
        if (typeof id !== 'string' || !id) throw new Error('テスト注文の作成に失敗');
        created.push(id);
      }
      await use(created);
    } finally {
      await Promise.all(created.map(async id => {
        const res = await request.delete(`/api/test/orders/${encodeURIComponent(id)}`);
        if (!res.ok()) throw new Error('テスト注文の削除に失敗');
      }));
    }
  },
});
```

- 破壊的操作（既存データの削除・更新）を含む seed は、その旨を fixtures.yaml の `provides` に明示する
- リポジトリ全体で 1 度だけ投入したい場合は `globalSetup`（config の `globalSetup` / `globalTeardown`）を用いる

## 4. ベース（type: base / test.extend）

`test.extend()` により、認証済み page・モック済み context・page object 等を合成したカスタムフィクスチャを提供する。上位（auth / mock / seed）に依存する場合は `depends_on` に依存先 `name` を記録し、責務を分離したまま合成する。

### 4.1 auth.fixture.ts（認証済み page を提供する base フィクスチャ）

認証済み画面を共有する参考実装。対象システムの初期画面に合わせる。

```ts
// tests/fixtures/auth.fixture.ts
import { test as base } from '@playwright/test';

type AuthFixtures = { authenticatedPage: import('@playwright/test').Page };

export const test = base.extend<AuthFixtures>({
  authenticatedPage: async ({ page }, use) => {
    // storageState は playwright.config.ts の projects.use.storageState で注入済み。
    // ここでは共通の前処理（ダッシュボード遷移等）を施した page を提供する。
    await page.goto('/dashboard');
    await use(page);
  },
});
```

- テスト側は `test('...', async ({ authenticatedPage }) => { ... })` の形で分割代入で受け取る
- 複数のフィクスチャ（認証 + モック等）を 1 つの base に合成する場合は、`mergeTests`（`@playwright/test`）で複数の `test.extend` を結合し、責務分離を保つ

## 5. .gitignore への追記提案

storageState は実トークンを含む。置き場が Git の除外の設定に入っていなければ、以下の追記を**提案**する（足すのは、対話で利用者が認めたときだけ）。確かめ方と、断られたときの続け方は `fixture-procedures.md` 5.1。

```gitignore
/.agent/.local/
```

- 機微情報の取り扱い・マスキングは `${PACKAGE_DIR}/references/evidence-policy.md` に従う

---

## 6. 関連 references

| 参照先 | 内容 |
|-------|------|
| `${PACKAGE_DIR}/references/playwright-test.md` | fixtures.yaml スキーマ・playwright.config.ts 骨子・実行規約・パターン規範・書き込み境界の SSOT |
| `${PACKAGE_DIR}/references/yaml-schema-analysis.md` | 材料 `analysis.yaml`（entry_points / external_dependencies / attack_surface_summary） |
| `${SKILL_DIR}/references/fixture-procedures.md` | 消費 → 検出 → 生成/拡充 → 出力 → 自己チェックの手順 |
