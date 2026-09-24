import { initChrome } from "./ui.js";

initChrome();
const pages = { board: () => import("./board.js"), insights: () => import("./insights.js") };
pages[document.body.dataset.page]?.().then((module) => module.init());
