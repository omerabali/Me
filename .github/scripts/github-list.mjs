// Herkese açık repoları, dillerini ve README'lerini tek dosyaya yazar: node .github/scripts/github-list.mjs dist/github.json
// GitHub, Render'ın başka sitelerle ortak IP'sini çoğu zaman geri çevirir; sunucu o zaman bu dosyayı okur (backend/app/services/github_sync.py).
import { writeFileSync } from 'node:fs';

const { GITHUB_API_URL, GITHUB_REPOSITORY_OWNER: owner, GITHUB_TOKEN } = process.env;
// Sunucunun GitHub yanıtından okuduğu alanlar
const FIELDS = ['id', 'name', 'created_at', 'pushed_at', 'html_url', 'description', 'homepage', 'language', 'topics', 'stargazers_count', 'forks_count', 'size', 'has_pages'];

/** 404'te null döner; başka hatada dosya hiç yazılmaz, yayındaki eski liste kalır. */
async function get(path, accept = 'application/vnd.github+json') {
  for (let attempt = 1; ; attempt++) {
    const res = await fetch(GITHUB_API_URL + path, { headers: { accept, authorization: `Bearer ${GITHUB_TOKEN}`, 'user-agent': 'portfolio-sync' } });
    if (res.ok) return res;
    if (res.status === 404) return null;
    if (attempt === 3) throw new Error(`${path}: ${res.status}`);
    await new Promise((done) => setTimeout(done, attempt * 2000));
  }
}

const taken_at = new Date().toISOString();
const found = [];
for (let page = 1; found.length === (page - 1) * 100; page++) {
  found.push(...(await (await get(`/users/${owner}/repos?type=owner&per_page=100&page=${page}`)).json()));
}

const own = found.filter((repo) => !repo.fork && !repo.private);
if (!own.length) throw new Error('GitHub hiç repo döndürmedi.');
const repos = [];
for (let i = 0; i < own.length; i += 10) {
  repos.push(...(await Promise.all(own.slice(i, i + 10).map(async (repo) => {
    const path = `/repos/${owner}/${repo.name}`;
    const [languages, readme] = await Promise.all([get(`${path}/languages`), get(`${path}/readme`, 'application/vnd.github.raw+json')]);
    return {
      ...Object.fromEntries(FIELDS.map((field) => [field, repo[field]])),
      languages: languages ? Object.keys(await languages.json()) : [],
      // Kodlaması (UTF-16 vb.) sunucuda çözülür
      readme: readme && Buffer.from(await readme.arrayBuffer()).toString('base64'),
    };
  }))));
}

writeFileSync(process.argv[2], JSON.stringify({ taken_at, owner, repos }));
console.log(`${repos.length} repo, ${repos.filter((repo) => repo.readme).length} README`);
