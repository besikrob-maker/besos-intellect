# ფონური კვლევის უსაფრთხო განთავსების გეგმა

ეს დოკუმენტი განთავსების თანმიმდევრობას აღწერს. სრული V6.0 აპი უკვე სინქრონიზებულია GitHub-ის `main/index.html`-ში და Cloudflare Workers production build წარმატებით დასრულდა. ეს თავისთავად არ ადასტურებს აპის საჯარო HTTPS მისამართს ან კვლევითი Worker-ის გაშვებას. **კვლევა არ ჩართო**, სანამ ზუსტი HTTPS აპის origin, რეალური KV namespace ID და Worker Secret არ იქნება დაყენებული და შემოწმებული. `file://` მისამართი CORS origin-ად არ გამოდგება.

## 0. სავალდებულო წინაპირობები

განთავსებამდე ყველა პუნქტი უნდა შესრულდეს:

- V6.0 სრული აპი უკვე დევს `main/index.html`-ში; Cloudflare build წარმატებულია. ცალკე უნდა დადასტურდეს მომხმარებლისთვის ხელმისაწვდომი HTTPS URL და მისი ზუსტი origin.
- დადასტურდეს აპის ზუსტი HTTPS origin, მაგალითად `https://app.example.com` (ბოლოში `/`-ის გარეშე).
- დადასტურდეს, რომ Cloudflare ანგარიშში Worker-ის განთავსება და Workers KV ხელმისაწვდომია.
- Google AI Studio-ში შემოწმდეს არჩეული Gemini მოდელის ხელმისაწვდომობა და Free Tier პირობები. უფასო კვოტა გარანტირებული არ არის.

თუ რომელიმე პირობა აკლია, შეჩერდი. არ ჩასვა გამოგონილი KV ID ან origin მხოლოდ იმისთვის, რომ preflight გაიაროს.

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
- `APP_ORIGIN` — აპის დადასტურებული HTTPS origin ზუსტად, ბილიკისა და ბოლო slash-ის გარეშე;
- `ALLOWED_FEED_HOSTS` — მხოლოდ იმ RSS/Atom დომენების hostname-ები, რომლებსაც ნამდვილად გამოიყენებ;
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

- `https://<worker-url>/health` — მოსალოდნელია `mode: "disabled"`, `researchEnabled: false`, ხოლო სწორად დაყენებული KV და Secret-ის შემთხვევაში `configured: true`.
- `https://<worker-url>/api/latest` — უნდა დააბრუნოს შენახული შედეგი და სტატუსი. ცარიელი შედეგი საწყის ეტაპზე ნორმალურია.

თუ `configured: false`, `/health` შეცდომას აჩვენებს, ან CORS აპის origin-ს არ იღებს, კვლევა არ ჩართო.

## 6. დაამატე საწყისი თემები და feed-ები

მხოლოდ რეალური namespace-ისა და Worker-ის განთავსების შემდეგ შეავსე KV:

```sh
npx wrangler kv key put --binding=RESEARCH_KV "research:topics" '["AI-ის გავლენა მცირე ბიზნესზე","ენერგეტიკის ტექნოლოგიური ტენდენციები"]' --remote
npx wrangler kv key put --binding=RESEARCH_KV "research:feeds" '["https://news.google.com/rss/search?q=AI&hl=ka&gl=GE&ceid=GE:ka"]' --remote
```

Feed-ის hostname აუცილებლად უნდა იყოს `ALLOWED_FEED_HOSTS`-ში. გამოიყენე მხოლოდ სანდო არხები; feed-ის ტექსტი არასანდო მონაცემად ითვლება.

## 7. აპთან ინტეგრაცია და Cron-ის ჩართვა

ამ ეტაპზე ჯერ კიდევ არ ჩართო Cron. ჯერ აპში უნდა დაემატოს `/api/latest`-ის რეალური წაკითხვა, სწორი HTTPS origin-იდან, შეცდომის/კვოტის სტატუსის ჩვენებით და ისე, რომ კვლევის შედეგი ფაქტების ავტომატურ დადასტურებად არ წარმოაჩინოს.

მხოლოდ აპთან ინტეგრაციისა და რეალურ მოწყობილობაზე შემოწმების შემდეგ შეიძლება `RESEARCH_ENABLED = "true"`-ზე შეცვლა და ხელახალი `npx wrangler deploy`.

Cron დაყენებულია დღეში ერთხელ, 05:00 UTC-ზე. Gemini-ის 429 პასუხი აღირიცხება როგორც `quota_limited`, ქსელური ჩავარდნა ან timeout — როგორც `upstream_unavailable`, სხვა არაწარმატებული HTTP პასუხი — როგორც `upstream_error`. ამ შეცდომებისას წინა წარმატებული კვლევა ინარჩუნება; ფასიან სერვისზე ავტომატური გადასვლა არ არსებობს. უფასო მოდელის კვოტის ამოწურვისას კვლევა უბრალოდ ვერ შესრულდება.

## გადამოწმების სია

- [ ] სრული აპი განთავსებულია და HTTPS origin დადასტურებულია.
- [ ] KV namespace ID რეალურია.
- [ ] `GEMINI_API_KEY` მხოლოდ Worker Secret-ად არის დამატებული.
- [ ] `npm test` და `npm run preflight` წარმატებულია.
- [ ] `/health` აჩვენებს `disabled` და `configured: true`.
- [ ] `/api/latest` და CORS შემოწმებულია.
- [ ] აპთან ინტეგრაცია გამოცდილია Android Chrome-ში.
- [ ] მხოლოდ ამის შემდეგ ჩაირთო Cron.

## ოფიციალური ცნობები

- [Wrangler KV namespace create და KV key put](https://developers.cloudflare.com/workers/wrangler/commands/kv/)
- [Cloudflare Workers KV-ის შექმნა და გამოყენება](https://developers.cloudflare.com/kv/get-started/)
- [Worker Secret-ის დამატება](https://developers.cloudflare.com/workers/configuration/secrets/)
- [Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/)
