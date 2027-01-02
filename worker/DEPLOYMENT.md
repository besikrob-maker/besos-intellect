# ფონური კვლევის უსაფრთხო განთავსების გეგმა

ეს დოკუმენტი განთავსების თანმიმდევრობას აღწერს. აპის HTTPS მისამართია `https://besikrob-maker.github.io/besos-intellect/`, ამიტომ production Worker-ის `APP_ORIGIN` უნდა იყოს ზუსტად `https://besikrob-maker.github.io` (ბილიკის გარეშე). `file://`-დან გახსნილ ჩამოტვირთულ HTML-ს შეუძლია ლოკალურად იმუშაოს, მაგრამ Worker-ის ქსელური ფუნქციებისთვის გამოიყენე HTTPS GitHub Pages მისამართი; production Worker-ზე `APP_ORIGIN = "null"` არ დააყენო. **კვლევა გამორთული დატოვე**, სანამ Worker-ის ახალი build, KV, Secrets და Android-იდან კავშირი არ შემოწმდება.

## 0. სავალდებულო წინაპირობები

განთავსებამდე ყველა პუნქტი უნდა შესრულდეს:

- GitHub Pages-ის ახალი აპი გამოქვეყნებულია და HTTPS URL ხელმისაწვდომია. Worker-ის `/health`-მა დაადასტურა `configured: true` და `researchEnabled: false`, მაგრამ live `buildVersion` არ ემთხვევა ამ რეპოზიტორიის ახალ build-ს: Worker-ის კოდი ჯერ ხელახლა უნდა განთავსდეს.
- production რეჟიმისთვის გამოიყენე მხოლოდ `APP_ORIGIN = "https://besikrob-maker.github.io"` — GitHub Pages-ის origin ბილიკის გარეშე. ჩამოტვირთული `file://` ფაილიდან Worker-ის ქსელური ფუნქციები production CORS-ით არ არის მხარდაჭერილი; ამისთვის გახსენი HTTPS GitHub Pages URL.
- დადასტურდეს, რომ Cloudflare ანგარიშში Worker-ის განთავსება და Workers KV ხელმისაწვდომია.
- Google AI Studio-ში შემოწმდეს არჩეული Gemini მოდელის ხელმისაწვდომობა და Free Tier პირობები. უფასო კვოტა გარანტირებული არ არის.

თუ რომელიმე პირობა აკლია, შეჩერდი. არ ჩასვა გამოგონილი KV ID ან origin მხოლოდ იმისთვის, რომ preflight გაიაროს.

## 0.1 Worker-ის განთავსება GitHub Actions-ით

რეპოზიტორიაში დამატებულია workflow **Deploy Cloudflare Worker**. ის იყენებს worker/wrangler.toml-ს, განათავსებს Worker-ს და შემდეგ ამოწმებს ახალ buildVersion-ს, researchEnabled: false-ს და დაცული endpoint-ების 401 პასუხს.

ერთჯერადი მომზადება:

1. Android Chrome-ში გახსენი [Cloudflare API Tokens](https://dash.cloudflare.com/profile/api-tokens), შექმენი token შაბლონით **Edit Cloudflare Workers** და შეზღუდე იმ ანგარიშით, სადაც besos-intelligence მდებარეობს. Token მხოლოდ შენ შეინახე — ჩატში არ გამომიგზავნო.
2. Cloudflare Dashboard-ის Workers & Pages გვერდიდან დააკოპირე **Account ID**.
3. გახსენი [GitHub Actions Secrets](https://github.com/besikrob-maker/besos-intellect/settings/secrets/actions) და აირჩიე **New repository secret**.
4. დაამატე ორი secret:
   - **CLOUDFLARE_API_TOKEN** — ახლად შექმნილი deploy token;
   - **CLOUDFLARE_ACCOUNT_ID** — Cloudflare Account ID.
5. გახსენი [Deploy Cloudflare Worker](https://github.com/besikrob-maker/besos-intellect/actions/workflows/deploy-worker.yml) და დააჭირე **Run workflow**. მომავალში worker/ საქაღალდეში ცვლილებები ავტომატურად გაუშვებს deploy-ს, თუ ეს secrets არსებობს.

ეს ორი GitHub secret მხოლოდ განთავსებისთვისაა. GEMINI_API_KEY და RESEARCH_ACCESS_TOKEN დატოვე Cloudflare Worker Secrets-ში; ისინი GitHub-ში არ გადაიტანო და ჩატში არავის გაუზიარო. თუ GitHub secrets ჯერ არ დაგიმატებია, workflow deploy-ს გამოტოვებს და ამის შესახებ შეტყობინებას დატოვებს.

ალტერნატივა: Cloudflare Workers Builds-ში GitHub ინტეგრაციის გამოყენებისას მიუთითე repository-ის root directory **worker**, production branch **main** და deploy command **npx wrangler deploy**. Root directory არ დატოვო repository-ის ზედა საქაღალდეზე, რადგან wrangler.toml worker/ საქაღალდეშია.

## 1. ლოკალური შემოწმება

ტერმინალში გახსენი repository-ის `worker` საქაღალდე:

```sh
cd worker
npm test
npm run preflight
```

ორივე ბრძანება წარმატებით უნდა დასრულდეს. მიმდინარე placeholder კონფიგურაციაზე `preflight` განზრახ აბრუნებს `BLOCKED`-ს.

## 2. შექმენი KV namespace

Cloudflare-ზე ავტორიზაციის შემდეგ:

```sh
npx wrangler login
npx wrangler kv namespace create RESEARCH_KV
```

შეინახე მიღებული namespace ID და ჩასვი `worker/wrangler.toml`-ში, `id = "..." ` ველში. ID საიდუმლო გასაღები არ არის, მაგრამ მაინც არ გამოიგონო.

## 3. შეავსე კონფიგურაცია — კვლევა გამორთული დატოვე

`worker/wrangler.toml`-ში:

- `id` — რეალური KV namespace ID;
- `APP_ORIGIN` — production აპისთვის ზუსტად `"https://besikrob-maker.github.io"` (არ დაამატო `/besos-intellect/` ბილიკი); production Worker-ზე `"null"` არ გამოიყენო;
- `ALLOWED_FEED_HOSTS` — RSS/Atom დომენების hostname-ები. საწყისი სარეზერვო წყაროებისთვის ჩასვი `news.google.com,feeds.bbci.co.uk,rss.arxiv.org`; `export.arxiv.org` შეგიძლია დატოვო ძველი კონფიგურაციების თავსებადობისთვის. Worker ავტომატურად ამატებს BBC Technology, BBC Business, BBC Science & Environment და arXiv cs.AI feed-ებს, თუ შესაბამისი hostname-ები დაშვებულია.
- `GEMINI_MODEL` — AI Studio-ში შემოწმებული მოდელის ID;
- `RESEARCH_ENABLED = "false"` — აუცილებლად უცვლელი დატოვე.

შემდეგ ხელახლა გაუშვი `npm test` და `npm run preflight`.

## 4. დაამატე Gemini გასაღები როგორც Worker Secret

```sh
npx wrangler secret put GEMINI_API_KEY
npx wrangler secret put RESEARCH_ACCESS_TOKEN
```

Wrangler თავად მოგთხოვს მნიშვნელობას და შეყვანისას დამალავს. გასაღები **არ** ჩაწერო:
- `wrangler.toml`-ში ან კოდის ფაილებში;
- GitHub commit/issue-ში;
- აპის HTML-ში;
- ჩატში ან სარეზერვო ფაილში.

Wrangler-ის `secret put` ახალი Worker ვერსიის განთავსებასაც იწვევს. ამიტომ ამ ეტაპზეც `RESEARCH_ENABLED` გამორთული უნდა იყოს.

## 5. განათავსე გამორთული Worker და შეამოწმე

`worker` საქაღალდიდან:

```sh
npx wrangler deploy
```

Cloudflare-ის მიერ დაბრუნებული Worker URL გახსენი:

- `https://<worker-url>/health` — მოსალოდნელია `mode: "disabled"`, `researchEnabled: false`, `configured: true` და `buildVersion: "2027-01-02-rss-backups-v1"`. ეს buildVersion ადასტურებს, რომ ახალი Worker კოდი რეალურად განთავსდა.
- `https://<worker-url>/api/latest` — დაცულია და სწორი `Authorization: Bearer <token>` ჰედერის გარეშე უნდა დააბრუნოს `401 unauthorized`. სწორი token-ით უნდა დააბრუნოს შენახული შედეგი და სტატუსი. ცარიელი შედეგი საწყის ეტაპზე ნორმალურია.

თუ `configured: false`, `/health` შეცდომას აჩვენებს, ან CORS აპის origin-ს არ იღებს, კვლევა არ ჩართო.

## 6. დაამატე საწყისი თემები და feed-ები

მხოლოდ რეალური namespace-ისა და Worker-ის განთავსების შემდეგ შეავსე KV:

საწყის ეტაპზე ნუ დაეყრდნობი მხოლოდ Google News-ს: მას შეიძლება დროებით ჰქონდეს `503`. Worker ავტომატურად ამატებს ოთხ უფასო სარეზერვო წყაროს — BBC Technology-ს, BBC Business-ს, BBC Science & Environment-სა და arXiv-ის AI კატეგორიას — თუ მათი hostname-ები `ALLOWED_FEED_HOSTS`-შია და feed-ების საერთო რაოდენობა 5-ს არ აჭარბებს. ამიტომ KV-ში საკმარისია ძირითადი Google News feed ან შენი საკუთარი feed-ები მიუთითო. Worker feed-ებს პარალელურად ამოწმებს; ერთი წყაროს ჩავარდნა დანარჩენების დამუშავებას არ აჩერებს. კვლევის 20 ჩანაწერის ლიმიტი წყაროებს შორის მორიგეობით ნაწილდება, რათა ერთი მაღალი მოცულობის feed-მა დანარჩენები არ დაჩრდილოს.

```sh
npx wrangler kv key put --binding=RESEARCH_KV "research:topics" '["AI-ის გავლენა მცირე ბიზნესზე","ენერგეტიკის ტექნოლოგიური ტენდენციები"]' --remote
npx wrangler kv key put --binding=RESEARCH_KV "research:feeds" '["https://news.google.com/rss/search?q=AI&hl=ka&gl=GE&ceid=GE:ka"]' --remote
```

ამ ბრძანების შესრულება ცვლის მხოლოდ KV-ში შენახულ feed-ების სიას; ის **არ** რთავს კვლევას და **არ** იძახებს Gemini-ს. თუ წყარო მიუწვდომელია, `/api/feed-check` აჩვენებს მის HTTP სტატუსს (მაგალითად, `503`); სხვა წყაროები ცალკე მოწმდება. Feed-ის hostname აუცილებლად უნდა იყოს `ALLOWED_FEED_HOSTS`-ში. გამოიყენე მხოლოდ სანდო არხები; feed-ის ტექსტი არასანდო მონაცემად ითვლება.

## 7. KV-ის უსაფრთხო შემოწმება (Gemini-ის გამოძახების გარეშე)

აპის token-ით ავტორიზაციის შემდეგ Worker-ს აქვს read-only endpoint:

`GET https://<worker-url>/api/preflight`

ეს endpoint მხოლოდ კითხულობს `research:topics` და `research:feeds` ჩანაწერებს, ამოწმებს JSON ფორმას და feed hostname-ის allowlist-ს. ის **არ** უკავშირდება RSS წყაროებს, **არ** იძახებს Gemini-ს, **არ** წერს KV-ში და **არ** რთავს კვლევას. პასუხში ჩანს მხოლოდ ჩანაწერების რაოდენობა და feed hostname-ები — არა token, Gemini key ან topic-ების ტექსტი. `safeToEnable` განზრახ ყოველთვის `false`-ია: ეს შემოწმება მარტო საკმარისი არ არის კვლევის ჩასართავად.

თუ პასუხია `status: "ok"`, KV ჩანაწერების ფორმატი სწორია. `status: "invalid"` შემთხვევაში `code` მიუთითებს შესამოწმებელ ჩანაწერზე. ეს endpoint არ ამოწმებს, რეალურად პასუხობს თუ არა RSS სერვერი.

## 8. აპთან ინტეგრაცია და Cron-ის ჩართვა

აპში დამატებულია Worker URL-ისა და პირადი token-ის ველები. `/api/latest` მოთხოვნა იყენებს `Authorization: Bearer ...`; token ინახება ამ ბრაუზერის localStorage-ში და არ არის ჩაშენებული HTML-ში. GitHub Pages-ის რეჟიმში Worker იღებს მხოლოდ `https://besikrob-maker.github.io` origin-ს. ადგილობრივი `file://` რეჟიმისთვის საჭიროა `APP_ORIGIN = "null"` და Worker-ის ხელახალი deploy; `null` origin თავისთავად არ ადგენს მომხმარებლის ვინაობას — რეალური დაცვა `RESEARCH_ACCESS_TOKEN`-ია.

Worker-ის განთავსების შემდეგ Android Chrome-ში გახსენი აპის HTTPS GitHub Pages მისამართი, შეიყვანე Worker URL და იგივე token აპის პარამეტრებში, შემდეგ გაუშვი კავშირის შემოწმება. ჩამოტვირთული `file://` ასლი Worker-ის ქსელური ტესტისთვის არ გამოიყენო. შეამოწმე, რომ token-ის გარეშე `/api/latest` აბრუნებს 401-ს, ხოლო სწორი token-ით აპი იღებს პასუხს. `RESEARCH_ENABLED` ამ ეტაპზეც დატოვე false.

Cron-ის ჩართვა შეიძლება მხოლოდ მას შემდეგ, რაც აპის კავშირი, token-ის დაცვა და რეალური მოწყობილობის ტესტი წარმატებით დასრულდება. ამის შემდეგ შეიძლება `RESEARCH_ENABLED = "true"`-ზე შეცვლა და ხელახალი `npx wrangler deploy`.

Cron დაყენებულია დღეში ერთხელ, 05:00 UTC-ზე. Gemini-ის 429 პასუხი აღირიცხება როგორც `quota_limited`, ქსელური ჩავარდნა ან timeout — როგორც `upstream_unavailable`, სხვა არაწარმატებული HTTP პასუხი — როგორც `upstream_error`. ამ შეცდომებისას წინა წარმატებული კვლევა ინარჩუნება; ფასიან სერვისზე ავტომატური გადასვლა არ არსებობს. უფასო მოდელის კვოტის ამოწურვისას კვლევა უბრალოდ ვერ შესრულდება.

## გადამოწმების სია

- [ ] სრული აპი განთავსებულია და HTTPS origin დადასტურებულია.
- [ ] KV namespace ID რეალურია.
- [ ] `GEMINI_API_KEY` და `RESEARCH_ACCESS_TOKEN` მხოლოდ Worker Secret-ებად არის დამატებული.
- [ ] `npm test` და `npm run preflight` წარმატებულია.
- [ ] `/health` აჩვენებს `disabled` და `configured: true`.
- [ ] `/api/latest` token-ის გარეშე აბრუნებს 401-ს, სწორი token-ით კი პასუხობს; CORS შემოწმებულია.
- [ ] აპთან ინტეგრაცია გამოცდილია Android Chrome-ში.
- [ ] მხოლოდ ამის შემდეგ ჩაირთო Cron.

## ოფიციალური ცნობები

- [Wrangler KV namespace create და KV key put](https://developers.cloudflare.com/workers/wrangler/commands/kv/)
- [Cloudflare Workers KV-ის შექმნა და გამოყენება](https://developers.cloudflare.com/kv/get-started/)
- [Worker Secret-ის დამატება](https://developers.cloudflare.com/workers/configuration/secrets/)
- [Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/)
