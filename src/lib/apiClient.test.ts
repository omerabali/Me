import { afterEach, describe, expect, it, vi } from 'vitest';

type Route = [status: number, body: unknown];

/** apiClient'ı temiz modül durumuyla, sahte fetch ve çerezle yükler. */
async function setup(routes: Record<string, Route>, cookie = '') {
  vi.resetModules();
  vi.stubGlobal('document', { cookie });
  const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => {
    const key = Object.keys(routes).find((path) => url.endsWith(path));
    if (!key) throw new TypeError('Failed to fetch');
    const [status, body] = routes[key];
    return new Response(JSON.stringify(body), { status });
  });
  vi.stubGlobal('fetch', fetchMock);

  const client = await import('./apiClient');
  const csrfSentTo = (path: string) => {
    const call = fetchMock.mock.calls.find(([url]) => url.endsWith(path));
    return new Headers(call?.[1]?.headers).get('X-CSRF-Token');
  };
  return { client, csrfSentTo };
}

const LOGIN: Route = [200, { authenticated: true, username: 'admin', csrf_token: 'from-login' }];

describe('admin session', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('sends the CSRF token from the login response when the cookie is not readable', async () => {
    const { client, csrfSentTo } = await setup({ '/auth/login': LOGIN, '/projects/7': [200, {}] });

    await client.loginAdmin('pw');
    await client.updateAdminProject(7, {});

    expect(csrfSentTo('/projects/7')).toBe('from-login');
  });

  it('prefers the cookie when it is readable', async () => {
    const { client, csrfSentTo } = await setup(
      { '/auth/login': LOGIN, '/projects/7': [200, {}] },
      'theme=dark; admin_csrf=from-cookie'
    );

    await client.loginAdmin('pw');
    await client.updateAdminProject(7, {});

    expect(csrfSentTo('/projects/7')).toBe('from-cookie');
  });

  it('asks for a new login when the session has no usable CSRF token', async () => {
    const me: Route = [200, { authenticated: true, username: 'admin' }];

    const withoutToken = await setup({ '/auth/me': me });
    expect((await withoutToken.client.checkAdminAuth()).authenticated).toBe(false);

    const withCookie = await setup({ '/auth/me': me }, 'admin_csrf=abc');
    expect((await withCookie.client.checkAdminAuth()).authenticated).toBe(true);
  });

  it('separates "not logged in" from "server unreachable"', async () => {
    const loggedOut = await setup({ '/auth/me': [401, { detail: 'x' }] });
    expect((await loggedOut.client.checkAdminAuth()).authenticated).toBe(false);

    const badGateway = await setup({ '/auth/me': [502, {}] });
    await expect(badGateway.client.checkAdminAuth()).rejects.toThrow('502');

    const offline = await setup({});
    await expect(offline.client.checkAdminAuth()).rejects.toThrow('Failed to fetch');
  });

  it('reports a failed logout instead of pretending it worked', async () => {
    const rejected = await setup({ '/auth/logout': [403, { detail: 'x' }] });
    await expect(rejected.client.logoutAdmin()).rejects.toThrow('oturum hâlâ açık');

    const alreadyOut = await setup({ '/auth/logout': [401, { detail: 'x' }] });
    await expect(alreadyOut.client.logoutAdmin()).resolves.toBeUndefined();
  });
});

describe('project page', () => {
  afterEach(() => vi.unstubAllGlobals());

  const row = (repo_name: string, slug: string) => ({ slug, repo_name, title_tr: repo_name });
  const NOT_FOUND: Route = [404, {}];

  it('opens a project from its old address', async () => {
    const { client } = await setup({
      '/api/projects/new_quiz_app': NOT_FOUND,
      '/api/projects': [200, [row('Me', 'me'), row('new_quiz_app', 'yeni-adres')]],
      '/api/projects/yeni-adres': [200, row('new_quiz_app', 'yeni-adres')],
    });

    expect((await client.fetchProjectPage('new_quiz_app'))?.slug).toBe('yeni-adres');
  });

  it('does not open a project that was taken off the site', async () => {
    const { client } = await setup({
      '/api/projects/terrawatch': NOT_FOUND,
      '/api/projects': [200, [row('Me', 'me')]],
    });

    expect(await client.fetchProjectPage('terrawatch')).toBeNull();
  });

  it('treats an empty project list as an API failure, so the backup is used', async () => {
    const { client } = await setup({ '/api/projects/terrawatch': NOT_FOUND, '/api/projects': [200, []] });

    await expect(client.fetchPublicProjects()).rejects.toThrow();
    await expect(client.fetchProjectPage('terrawatch')).rejects.toThrow();
  });
});
