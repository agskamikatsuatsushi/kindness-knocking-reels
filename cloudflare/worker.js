// Cloudflare Worker: the "alarm clock". At each scheduled time it asks GitHub
// to run the Make Reel workflow for the right Page.
//
// Needs these Worker settings (Settings > Variables and Secrets):
//   GH_OWNER  = your GitHub username            (text)
//   GH_REPO   = story-studio                     (text)
//   GH_TOKEN  = fine-grained GitHub token        (secret, Actions: Read and write)

// Cron times are UTC. WIB = UTC + 7.
const SCHEDULE = {
  "30 17 * * *": "karma",    // 00:30 WIB
  "30 23 * * *": "karma",    // 06:30 WIB
  "30 2 * * *": "karma",     // 09:30 WIB
  "30 18 * * *": "kindness", // 01:30 WIB
  "30 0 * * *": "kindness",  // 07:30 WIB
  "30 13 * * *": "kindness", // 20:30 WIB
};

async function dispatch(env, page) {
  const url = `https://api.github.com/repos/${env.GH_OWNER}/${env.GH_REPO}/actions/workflows/make-reel.yml/dispatches`;
  const res = await fetch(url, {
    method: "POST",
    headers: {
      "Authorization": `Bearer ${env.GH_TOKEN}`,
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "story-studio",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: "main", inputs: { page, dry_run: "false" } }),
  });
  if (res.status !== 204) {
    throw new Error(`GitHub said ${res.status}: ${await res.text()}`);
  }
}

export default {
  async scheduled(event, env, ctx) {
    const page = SCHEDULE[event.cron];
    if (!page) throw new Error(`No page for cron "${event.cron}"`);
    await dispatch(env, page);
  },
  async fetch() {
    return new Response("story-studio alarm is running", { status: 200 });
  },
};
