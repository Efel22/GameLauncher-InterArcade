/* ============================================================
   LOGO MODE

   'image' -> use name_interbayamon.png
   'text'  -> use INTER / BAYAMÓN CSS badges
   ============================================================ */

const LOGO_MODE = "image";

/*
   Path to the cartridge frame artwork used behind every poster.
*/

const CARTRIDGE_IMAGE = "assets/images/launcher/stylized_game_cartridge.png";

/*
   Reads the --card-scale CSS variable so JS-driven sizing
   (card height, carousel spacing) stays in sync with the
   CSS-driven sizing (card/poster width) whenever you change
   --card-scale in :root.
*/

function getCardScale() {
  const raw = getComputedStyle(document.documentElement).getPropertyValue(
    "--card-scale",
  );

  const value = parseFloat(raw);

  return Number.isFinite(value) ? value : 1;
}

/*
   The card box (--card-w / --card-h) has to match the real
   width:height ratio of the cartridge artwork, or else
   object-fit stretches/shrinks the frame and the poster slot
   (sized as a % of the card) no longer lines up with it.

   The first time the cartridge image loads, we read its
   natural size and rewrite --card-h to match the card's
   scaled width exactly, so every card is sized to the
   artwork's real proportions at whatever --card-scale is set.
*/

let cartridgeRatioLocked = false;

function lockCartridgeRatio(frameImg) {
  if (cartridgeRatioLocked) {
    return;
  }

  if (!frameImg.naturalWidth || !frameImg.naturalHeight) {
    return;
  }

  cartridgeRatioLocked = true;

  const root = document.documentElement;

  const baseCardW = parseFloat(
    getComputedStyle(root).getPropertyValue("--card-w"),
  );

  const scaledCardW = baseCardW * getCardScale();

  const ratio = frameImg.naturalHeight / frameImg.naturalWidth;

  root.style.setProperty("--card-h", scaledCardW * ratio + "px");
}

/* ============================================================
   GAMES DATA
   ============================================================ */

let GAMES = [];

/* ============================================================
   CAROUSEL STATE
   ============================================================ */

let currentIndex = 0;

/*
   How far apart the cards are horizontally, at --card-scale: 1.
   This scales automatically with --card-scale so cards stay
   proportionally spaced no matter how big you make them.
*/

const BASE_CARD_SPACING = 150;

/*
   How much smaller the side cards become.

   Center card = 1.25
   One card away = 0.82
   Two cards away = 0.65
*/

const CENTER_SCALE = 1.25;

const SIDE_SCALE = 0.82;

const FAR_SCALE = 0.65;

/* ============================================================
   CREATE GAME CARDS
   ============================================================ */

function renderGames(games) {
  const track = document.getElementById("gameGrid");

  const indicators = document.getElementById("carouselIndicators");

  track.innerHTML = "";

  indicators.innerHTML = "";

  games.forEach((game, index) => {
    /*
       Create card wrapper
    */

    const wrap = document.createElement("div");

    wrap.className = "game-card-wrap";

    wrap.dataset.index = index;

    wrap.title = game.name;

    /*
       Create card stage (cartridge frame + poster slot)
    */

    const card = document.createElement("div");

    card.className = "game-card";

    /*
       Cartridge frame artwork, drawn on top so its
       border/shape reads as the "case" around the poster.
    */

    const frame = new Image();

    frame.className = "cartridge-frame";

    frame.alt = "";

    frame.draggable = false;

    frame.addEventListener("load", () => lockCartridgeRatio(frame));

    frame.src = CARTRIDGE_IMAGE;

    /*
       Poster slot: the inset window that holds the
       game's poster art, rounded and padded to sit
       inside the cartridge artwork.
    */

    const slot = document.createElement("div");

    slot.className = "poster-slot";

    const img = new Image();

    img.alt = game.name;

    img.src = game.poster;

    img.draggable = false;

    img.onerror = () => {
      slot.innerHTML = `<div class="no-poster">
          No Poster
          <br>
          ${game.name}
        </div>`;
    };

    slot.appendChild(img);

    card.appendChild(slot);

    card.appendChild(frame);

    /*
       Game title
    */

    const titleEl = document.createElement("div");

    titleEl.className = "game-title";

    titleEl.textContent = game.name;

    /*
       Game type
    */

    const typeEl = document.createElement("div");

    typeEl.className = "game-type";

    typeEl.textContent = game.type || "—";

    /*
       Put everything together
    */

    wrap.appendChild(card);

    wrap.appendChild(titleEl);

    wrap.appendChild(typeEl);

    /*
       Clicking a game:
       
       - If it is already centered -> launch
       - Otherwise -> move it to center
    */

    wrap.addEventListener("click", () => {
      if (index === currentIndex) {
        launchGame(game);
      } else {
        currentIndex = index;

        updateCarousel();
      }
    });

    track.appendChild(wrap);

    /*
       Create indicator dot
    */

    const indicator = document.createElement("button");

    indicator.className = "carousel-indicator";

    indicator.setAttribute("aria-label", `Select ${game.name}`);

    indicator.addEventListener("click", () => {
      currentIndex = index;

      updateCarousel();
    });

    indicators.appendChild(indicator);
  });

  updateCarousel();
}

/* ============================================================
   UPDATE CAROUSEL

   This is the main part that creates the
   Just Dance-style visual layout.
   ============================================================ */

function updateCarousel() {
  const cards = document.querySelectorAll(".game-card-wrap");

  const indicators = document.querySelectorAll(".carousel-indicator");

  const cardSpacing = BASE_CARD_SPACING * getCardScale();

  cards.forEach((card, index) => {
    /*
       Calculate the card's position relative
       to the currently selected game.
    */

    let offset = index - currentIndex;

    /*
       With a small number of games, make the
       carousel wrap around.

       Example:

       Current = 0

       Game 3 becomes the card immediately
       to the left instead of being far away.
    */

    const total = GAMES.length;

    if (offset > total / 2) {
      offset -= total;
    }

    if (offset < -total / 2) {
      offset += total;
    }

    /*
       Horizontal position
    */

    const x = offset * cardSpacing;

    /*
       Scale depending on distance
    */

    let scale = FAR_SCALE;

    if (offset === 0) {
      scale = CENTER_SCALE;
    } else if (Math.abs(offset) === 1) {
      scale = SIDE_SCALE;
    }

    /*
       Cards further away become less visible.
    */

    let opacity = 0.35;

    if (Math.abs(offset) === 1) {
      opacity = 0.72;
    }

    if (offset === 0) {
      opacity = 1;
    }

    /*
       Blur distant cards slightly.

       The center card stays completely sharp.
    */

    let blur = 1.5;

    if (offset === 0) {
      blur = 0;
    }

    /*
       Apply visual state
    */

    card.style.transform = `translate(-50%, -50%) translateX(${x}px) scale(${scale})`;

    card.style.opacity = opacity;

    card.style.filter = `blur(${blur}px)`;

    /*
       Z-index

       Center should always be above side cards.
    */

    card.style.zIndex = 10 - Math.abs(offset);

    /*
       State classes
    */

    card.classList.remove("is-center", "is-side");

    if (offset === 0) {
      card.classList.add("is-center");
    } else {
      card.classList.add("is-side");
    }
  });

  /*
     Update indicator dots
  */

  indicators.forEach((indicator, index) => {
    indicator.classList.toggle("active", index === currentIndex);
  });
}

/* ============================================================
   PREVIOUS GAME
   ============================================================ */

function previousGame() {
  if (GAMES.length === 0) {
    return;
  }

  currentIndex--;

  if (currentIndex < 0) {
    currentIndex = GAMES.length - 1;
  }

  updateCarousel();
}

/* ============================================================
   NEXT GAME
   ============================================================ */

function nextGame() {
  if (GAMES.length === 0) {
    return;
  }

  currentIndex++;

  if (currentIndex >= GAMES.length) {
    currentIndex = 0;
  }

  updateCarousel();
}

/* ============================================================
   ARROW BUTTONS
   ============================================================ */

document.getElementById("prevButton").addEventListener("click", previousGame);

document.getElementById("nextButton").addEventListener("click", nextGame);

/* ============================================================
   OPEN THE COMMAND MENU
   ============================================================ */

function isLauncherDialogOpen() {
  return Boolean(document.querySelector("dialog[open]"));
}

function openCommandMenu() {
  const dialog = document.getElementById("command-dialog");
  if (!isLauncherDialogOpen()) {
    dialog.showModal();
    document.getElementById("change-text-size-command").focus();
  }
}

document.addEventListener("keydown", (event) => {
  if (
    event.ctrlKey &&
    event.shiftKey &&
    !event.altKey &&
    event.key.toLowerCase() === "a" &&
    !isLauncherDialogOpen()
  ) {
    event.preventDefault();
    openCommandMenu();
  }
});

/* ============================================================
   KEYBOARD CONTROLS
   ============================================================ */

document.addEventListener("keydown", (event) => {
  if (isLauncherDialogOpen()) {
    return;
  }

  /*
       Do not interfere with typing
       into an input if one is ever added.
    */

  if (event.target.tagName === "INPUT" || event.target.tagName === "TEXTAREA") {
    return;
  }

  if (event.key === "ArrowLeft") {
    event.preventDefault();

    previousGame();
  }

  if (event.key === "ArrowRight") {
    event.preventDefault();

    nextGame();
  }

  /*
       Enter launches the currently
       selected game.
    */

  if (event.key === "Enter") {
    event.preventDefault();

    const game = GAMES[currentIndex];

    if (game) {
      launchGame(game);
    }
  }
});

/* ============================================================
   XBOX / GAMEPAD CONTROLS
   ============================================================ */

let previousGamepadA = false;
let gamepadDirection = 0;
let nextGamepadMoveAt = 0;

function pollGamepad(timestamp) {
  if (isLauncherDialogOpen()) {
    previousGamepadA = false;
    gamepadDirection = 0;
    requestAnimationFrame(pollGamepad);
    return;
  }

  if (typeof navigator.getGamepads === "function") {
    const gamepad = Array.from(navigator.getGamepads()).find(
      (pad) => pad && pad.connected,
    );

    if (gamepad) {
      const left = Boolean(gamepad.buttons[14]?.pressed) || gamepad.axes[0] < -0.5;
      const right = Boolean(gamepad.buttons[15]?.pressed) || gamepad.axes[0] > 0.5;
      const direction = left === right ? 0 : left ? -1 : 1;

      if (direction !== 0) {
        if (direction !== gamepadDirection) {
          if (direction < 0) {
            previousGame();
          } else {
            nextGame();
          }

          nextGamepadMoveAt = timestamp + 350;
        } else if (timestamp >= nextGamepadMoveAt) {
          if (direction < 0) {
            previousGame();
          } else {
            nextGame();
          }

          nextGamepadMoveAt = timestamp + 180;
        }
      }

      gamepadDirection = direction;

      const aPressed = Boolean(gamepad.buttons[0]?.pressed);

      if (aPressed && !previousGamepadA) {
        const game = GAMES[currentIndex];

        if (game) {
          launchGame(game);
        }
      }

      previousGamepadA = aPressed;
    } else {
      previousGamepadA = false;
      gamepadDirection = 0;
    }
  }

  requestAnimationFrame(pollGamepad);
}

/* ============================================================
   LAUNCH GAME

   The browser sends the game path to
   __launcher.py.

   The Python server handles subprocess.Popen().
   ============================================================ */

function launchGame(game) {
  if (typeof game.exe === "string" && /^https?:\/\//i.test(game.exe)) {
    fetch("/launch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ html: game.exe }),
    })
      .then(readApiResponse)
      .then(({ url }) => {
        if (typeof url !== "string" || !url.startsWith("/webgl-wrapper?")) {
          throw new Error("The server did not return a WebGL wrapper URL.");
        }

        window.open(url, "_self");
      })
      .catch((error) => {
        console.error(`Could not open WebGL game "${game.name}":`, error);
        showToast(`Could not open "${game.name}": ${error.message}`);
      });
    return;
  }

  const selectedCard =
    document.querySelector(
      `.game-card-wrap[data-index="${currentIndex}"]`
    );

  if (!selectedCard) {
    return;
  }

  const cardEl =
    selectedCard.querySelector('.game-card');

  if (!cardEl) {
    startLoadingScreen(game);
    return;
  }

  /* ------------------------------------------------------------
     Find the starting position of the whole card
     (poster + cartridge frame together)
     ------------------------------------------------------------ */

  const startRect =
    cardEl.getBoundingClientRect();

  /* ------------------------------------------------------------
     Clone the entire card — poster slot AND cartridge frame —
     so both scale up together
     ------------------------------------------------------------ */

  const flyingPoster =
    document.createElement('div');

  flyingPoster.className = 'flying-poster';

  const clonedCard =
    cardEl.cloneNode(true);

  flyingPoster.appendChild(clonedCard);

  document.body.appendChild(flyingPoster);

  /* Starting position (matches the card exactly) */

  flyingPoster.style.left = startRect.left + 'px';
  flyingPoster.style.top = startRect.top + 'px';
  flyingPoster.style.width = startRect.width + 'px';
  flyingPoster.style.height = startRect.height + 'px';

  /* Force browser to render starting position */

  flyingPoster.getBoundingClientRect();

  /* ------------------------------------------------------------
     Target size: big and centered. Keeps the card's own
     width:height ratio so the cartridge frame never distorts.
     ------------------------------------------------------------ */

  const cardRatio =
    startRect.height / startRect.width;

  const targetHeight =
    Math.min(window.innerHeight * 0.75, 650);

  const targetWidth =
    targetHeight / cardRatio;

  const targetLeft =
    (window.innerWidth - targetWidth) / 2;

  const targetTop =
    (window.innerHeight - targetHeight) / 2;

  requestAnimationFrame(() => {

    flyingPoster.classList.add('is-expanded');

    flyingPoster.style.left = targetLeft + 'px';
    flyingPoster.style.top = targetTop + 'px';
    flyingPoster.style.width = targetWidth + 'px';
    flyingPoster.style.height = targetHeight + 'px';

  });

  /* ------------------------------------------------------------
     Hold, then fade into the loading screen
     ------------------------------------------------------------ */

  setTimeout(() => {

    flyingPoster.classList.add('is-fading');

    setTimeout(() => {

      flyingPoster.remove();

      startLoadingScreen(game);

    }, 700);

  }, 1800);

}

function startLoadingScreen(game) {

  const loadingScreen =
    document.getElementById('loading-screen');

  const progress =
    document.getElementById('loading-progress');

  const loadingText =
    document.getElementById('loading-text');


  loadingScreen.classList.add('show');

  progress.style.width = '1%';

  /* Actually launch the game */

  fetch('/launch', {

    method: 'POST',

    headers: {
      'Content-Type': 'application/json'
    },

    body: JSON.stringify({
      exe: game.exe
    })

  })

  .then(
    res =>
      res.json().catch(
        () => ({
          ok: false,
          error: `HTTP ${res.status}`
        })
      )
  )

  .then(data => {

    if (data.ok) {

      setTimeout(() => {
        loadingScreen.classList.remove('show');
      }, 500);

    } else {

      loadingText.textContent =
        `Could not launch "${game.name}"`;

      setTimeout(() => {
        loadingScreen.classList.remove('show');
      }, 2000);

    }

  })

  .catch(() => {

    loadingText.textContent =
      'Could not reach launcher server.';

    setTimeout(() => {
      loadingScreen.classList.remove('show');
    }, 2500);

  });

  let elapsed = 0;

  const totalTime = 10000;

  const interval =
    setInterval(() => {

      elapsed += 100;

      const percent =
        Math.min(
          (elapsed / totalTime) * 100,
          100
        );

      progress.style.width =
        percent + '%';


      /* Change the fake loading messages */

      if (percent < 20) {

        loadingText.textContent =
          'Loading game data...';

      } else if (percent < 45) {

        loadingText.textContent =
          'Hang in there...';

      } else if (percent < 70) {

        loadingText.textContent =
          'Preparing cool awesomeness...';

      } else if (percent < 90) {

        loadingText.textContent =
          'Starting game...';

      } else if (percent < 95) {

        loadingText.textContent =
          'I <3 Inter Bayamón';

      } else {

        loadingText.textContent =
          'Almost ready...';

      }


      /* --------------------------------------------------------
         Finished
         -------------------------------------------------------- */

      if (elapsed >= totalTime) {

        clearInterval(interval);

        loadingText.textContent =
          'Launching!';


        

      }

    }, 100);

}

// function launchGame(game) {
//   showToast(`Launching "${game.name}"...`);

//   fetch("/launch", {
//     method: "POST",

//     headers: {
//       "Content-Type": "application/json",
//     },

//     body: JSON.stringify({
//       exe: game.exe,
//     }),
//   })
//     .then((res) =>
//       res.json().catch(() => ({
//         ok: false,
//         error: `HTTP ${res.status}`,
//       })),
//     )

//     .then((data) => {
//       if (data.ok) {
//         showToast(`Launched "${game.name}"`);
//       } else {
//         showToast(
//           `Could not launch "${game.name}": ${data.error || "unknown error"}`,
//         );
//       }
//     })

//     .catch(() => {
//       showToast(
//         `Could not reach __launcher.py — run it and open this page from there.`,
//       );
//     });
// }

/* ============================================================
   TOAST
   ============================================================ */

let toastTimer = null;

function showToast(message) {
  const toast = document.getElementById("toast");

  toast.textContent = message;

  toast.classList.add("show");

  clearTimeout(toastTimer);

  toastTimer = setTimeout(() => toast.classList.remove("show"), 2500);
}

async function readApiResponse(response) {
  const payload = await response.json();
  if (!response.ok || payload.ok === false) {
    throw new Error(payload.error || `Request failed: HTTP ${response.status}`);
  }

  return payload;
}

async function refreshGameCatalog() {
  const response = await fetch("/games");
  const games = await response.json();

  if (!response.ok || !Array.isArray(games)) {
    throw new Error(`Could not load game catalog: HTTP ${response.status}`);
  }

  GAMES = games;
  currentIndex = 0;
  renderGames(GAMES);
  document.querySelector(".carousel-hint").textContent = GAMES.length
    ? "Use ← → or D-pad / left stick to browse • Press Enter or A to play • Ctrl+Shift+A for commands"
    : "No games found with both a valid game file and poster. Press Ctrl+Shift+A for commands.";
}

const commandDialog = document.getElementById("command-dialog");
const commandList = document.getElementById("command-list");
const textSizeDialog = document.getElementById("text-size-dialog");
const textSizeForm = document.getElementById("text-size-form");
const textSizeSelect = document.getElementById("text-size-select");
const addGameDialog = document.getElementById("add-game-dialog");
const addGameForm = document.getElementById("add-game-form");
const addGameStatus = document.getElementById("add-game-status");
const editGameDialog = document.getElementById("edit-game-dialog");
const editGameForm = document.getElementById("edit-game-form");
const editGameTarget = document.getElementById("edit-game-target");
const editGameFolder = document.getElementById("edit-game-folder");
const editGameEntryPoint = document.getElementById("edit-game-entry-point");
const editGamePoster = document.getElementById("edit-game-poster");
const editGameStatus = document.getElementById("edit-game-status");

const TEXT_SIZE_STORAGE_KEY = "inter-arcade-text-size";
const TEXT_SIZE_OPTIONS = new Set(["small", "default", "large"]);
let currentTextSize = "default";
let activeGameUploadId = null;
let gameUploadInProgress = false;

function applyTextSize(size, savePreference) {
  if (!TEXT_SIZE_OPTIONS.has(size)) {
    throw new Error(`Unsupported text size: ${size}`);
  }

  currentTextSize = size;
  document.documentElement.dataset.textSize = size;

  if (savePreference) {
    try {
      localStorage.setItem(TEXT_SIZE_STORAGE_KEY, size);
      return true;
    } catch (error) {
      console.error("Could not save the text-size preference:", error);
      return false;
    }
  }

  return true;
}

try {
  const savedTextSize = localStorage.getItem(TEXT_SIZE_STORAGE_KEY);
  if (savedTextSize && TEXT_SIZE_OPTIONS.has(savedTextSize)) {
    applyTextSize(savedTextSize, false);
  }
} catch (error) {
  console.error("Could not read the text-size preference:", error);
}

function openAddGameDialog() {
  addGameForm.reset();
  document.getElementById("new-game-entry-point").replaceChildren(
    new Option("Select a game folder first", ""),
  );
  document.getElementById("new-game-entry-point").disabled = true;
  addGameStatus.textContent = "";
  updateEntryPointOptions();
  commandDialog.close();
  addGameDialog.showModal();
  document.getElementById("new-game-name").focus();
}

function openEditGameDialog() {
  editGameForm.reset();
  editGameStatus.textContent = "";
  editGameTarget.replaceChildren(new Option("Choose a game", ""));

  GAMES.forEach((game) => {
    const format = game.kind === "webgl" ? "WebGL" : "Windows";
    editGameTarget.add(new Option(`${game.name} (${format})`, game.id));
  });
  editGameTarget.disabled = GAMES.length === 0;
  editGameTarget.required = GAMES.length > 0;
  updateEditEntryPointOptions();

  commandDialog.close();
  editGameDialog.showModal();
  if (GAMES.length > 0) {
    editGameTarget.focus();
  } else {
    editGameStatus.textContent = "There are no games in the catalog to edit.";
    document.getElementById("cancel-edit-game").focus();
  }
}

function openTextSizeDialog() {
  textSizeSelect.value = currentTextSize;
  commandDialog.close();
  textSizeDialog.showModal();
  textSizeSelect.focus();
}

document.getElementById("change-text-size-command").addEventListener("click", openTextSizeDialog);
document.getElementById("add-game-command").addEventListener("click", openAddGameDialog);
document.getElementById("edit-game-command").addEventListener("click", openEditGameDialog);
document.getElementById("close-command-menu").addEventListener("click", () => commandDialog.close());
document.getElementById("cancel-text-size").addEventListener("click", () => textSizeDialog.close());

commandList.addEventListener("keydown", (event) => {
  const items = Array.from(commandList.querySelectorAll('[role="menuitem"]'));
  const currentIndex = items.indexOf(document.activeElement);
  let nextIndex = currentIndex;

  if (event.key === "ArrowDown") {
    nextIndex = (currentIndex + 1) % items.length;
  } else if (event.key === "ArrowUp") {
    nextIndex = (currentIndex - 1 + items.length) % items.length;
  } else if (event.key === "Home") {
    nextIndex = 0;
  } else if (event.key === "End") {
    nextIndex = items.length - 1;
  } else {
    return;
  }

  event.preventDefault();
  items[nextIndex].focus();
});

textSizeForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const saved = applyTextSize(textSizeSelect.value, true);
  textSizeDialog.close();
  showToast(saved
    ? "Text size updated."
    : "Text size changed for this session, but the preference could not be saved.");
});

const gameFolderInput = document.getElementById("new-game-folder");
const gameFormatInput = document.getElementById("new-game-format");
const entryPointSelect = document.getElementById("new-game-entry-point");
const addGameSubmit = document.getElementById("submit-add-game");
const addGameCancel = document.getElementById("cancel-add-game");
const editGameSubmit = document.getElementById("submit-edit-game");
const editGameCancel = document.getElementById("cancel-edit-game");

function setEntryPointOptions(input, select, label, gameKind, emptyPrefix) {
  const extension = gameKind === "webgl" ? ".html" : ".exe";
  const entryLabel = gameKind === "webgl" ? "Main HTML page" : "Game executable";
  const entryFiles = Array.from(input.files)
    .filter((file) => file.name.toLowerCase().endsWith(extension))
    .sort((left, right) =>
      left.webkitRelativePath.localeCompare(right.webkitRelativePath),
    );

  label.textContent = entryLabel;
  select.replaceChildren();

  if (entryFiles.length === 0) {
    select.add(new Option(
      `${emptyPrefix} ${gameKind === "webgl" ? "HTML pages" : ".exe files"} found in this folder`,
      "",
    ));
    select.disabled = true;
    select.required = false;
    return;
  }

  select.add(new Option(`Choose ${entryLabel.toLowerCase()}`, ""));
  entryFiles.forEach((file) => {
    select.add(new Option(file.webkitRelativePath, file.webkitRelativePath));
  });
  select.disabled = false;
  select.required = true;

  if (entryFiles.length === 1) {
    select.value = entryFiles[0].webkitRelativePath;
  }
}

function updateEntryPointOptions() {
  setEntryPointOptions(
    gameFolderInput,
    entryPointSelect,
    document.getElementById("new-game-entry-label"),
    gameFormatInput.value,
    "No",
  );
}

function updateEditEntryPointOptions() {
  const selectedGame = GAMES.find((game) => game.id === editGameTarget.value);
  const gameKind = selectedGame?.kind || "desktop";
  setEntryPointOptions(
    editGameFolder,
    editGameEntryPoint,
    document.getElementById("edit-game-entry-label"),
    gameKind,
    "No replacement",
  );
  if (!editGameFolder.files.length) {
    editGameEntryPoint.replaceChildren(
      new Option("Select a replacement folder first", ""),
    );
    editGameEntryPoint.disabled = true;
    editGameEntryPoint.required = false;
  }
}

gameFolderInput.addEventListener("change", updateEntryPointOptions);
gameFormatInput.addEventListener("change", updateEntryPointOptions);
editGameTarget.addEventListener("change", () => {
  editGameFolder.value = "";
  updateEditEntryPointOptions();
});
editGameFolder.addEventListener("change", updateEditEntryPointOptions);

async function beginGameUpload() {
  const response = await fetch("/games/upload", { method: "POST" });
  const result = await readApiResponse(response);
  activeGameUploadId = result.uploadId;
  return activeGameUploadId;
}

async function uploadGameFiles(uploadId, files, statusElement) {
  for (let index = 0; index < files.length; index += 1) {
    const file = files[index];
    const relativePath = file.webkitRelativePath;
    if (!relativePath) {
      throw new Error("The browser did not provide the selected folder's file paths.");
    }

    statusElement.textContent =
      `Uploading game files (${index + 1} of ${files.length}): ${relativePath}`;
    const response = await fetch(
      `/games/upload-file?id=${encodeURIComponent(uploadId)}&path=${encodeURIComponent(relativePath)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: file,
      },
    );
    await readApiResponse(response);
  }
}

async function uploadGamePoster(uploadId, posterFile, statusElement) {
  if (!posterFile) {
    return;
  }

  statusElement.textContent = "Uploading poster...";
  const response = await fetch(
    `/games/upload-poster?id=${encodeURIComponent(uploadId)}&name=${encodeURIComponent(posterFile.name)}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: posterFile,
    },
  );
  await readApiResponse(response);
}

async function cancelActiveUpload() {
  if (!activeGameUploadId) {
    return;
  }

  const uploadId = activeGameUploadId;
  activeGameUploadId = null;
  try {
    await readApiResponse(
      await fetch(`/games/cancel-upload?id=${encodeURIComponent(uploadId)}`, {
        method: "POST",
      }),
    );
  } catch (error) {
    console.error("Could not clean up the game upload:", error);
  }
}

function registerUploadDialog(dialog) {
  dialog.addEventListener("cancel", (event) => {
    if (gameUploadInProgress) {
      event.preventDefault();
    }
  });
  dialog.addEventListener("close", () => {
    void cancelActiveUpload();
  });
}

registerUploadDialog(addGameDialog);
registerUploadDialog(editGameDialog);

addGameCancel.addEventListener("click", () => {
  if (!gameUploadInProgress) {
    addGameDialog.close();
  }
});

editGameCancel.addEventListener("click", () => {
  if (!gameUploadInProgress) {
    editGameDialog.close();
  }
});

addGameForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  const gameFiles = Array.from(gameFolderInput.files);
  const posterFile = document.getElementById("new-game-poster").files[0];
  const name = document.getElementById("new-game-name").value.trim();
  const gameType = document.getElementById("new-game-type").value.trim() || "Game";
  const gameKind = gameFormatInput.value;
  const entryPoint = entryPointSelect.value;

  if (gameFiles.length === 0 || !posterFile || !entryPoint) {
    addGameStatus.textContent = gameKind === "webgl"
      ? "Choose a WebGL folder, its main HTML page, and a poster image."
      : "Choose a game folder, an executable, and a poster image.";
    return;
  }

  gameUploadInProgress = true;
  addGameSubmit.disabled = true;
  addGameCancel.disabled = true;

  try {
    addGameStatus.textContent = "Preparing upload...";
    const uploadId = await beginGameUpload();
    await uploadGameFiles(uploadId, gameFiles, addGameStatus);
    await uploadGamePoster(uploadId, posterFile, addGameStatus);

    addGameStatus.textContent = "Installing game files...";
    await readApiResponse(await fetch("/games", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ uploadId, name, type: gameType, gameKind, entryPoint }),
    }));
    activeGameUploadId = null;

    try {
      await refreshGameCatalog();
    } catch (error) {
      console.error("Game was added but the carousel could not refresh:", error);
    }

    addGameDialog.close();
    showToast(`Added "${name}" to the game list.`);
  } catch (error) {
    console.error("Could not add game:", error);
    addGameStatus.textContent = `Could not add game: ${error.message}`;
    await cancelActiveUpload();
  } finally {
    gameUploadInProgress = false;
    addGameSubmit.disabled = false;
    addGameCancel.disabled = false;
  }
});

editGameForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  const game = GAMES.find((item) => item.id === editGameTarget.value);
  const gameFiles = Array.from(editGameFolder.files);
  const posterFile = editGamePoster.files[0];
  const entryPoint = editGameEntryPoint.value;
  const replaceFiles = gameFiles.length > 0;

  if (!game) {
    editGameStatus.textContent = "Choose a game to edit.";
    return;
  }
  if (!replaceFiles && !posterFile) {
    editGameStatus.textContent = "Choose a replacement folder, a poster, or both.";
    return;
  }
  if (replaceFiles && !entryPoint) {
    editGameStatus.textContent = game.kind === "webgl"
      ? "Choose the main HTML page from the replacement folder."
      : "Choose the executable from the replacement folder.";
    return;
  }

  gameUploadInProgress = true;
  editGameSubmit.disabled = true;
  editGameCancel.disabled = true;

  try {
    editGameStatus.textContent = "Preparing update...";
    const uploadId = await beginGameUpload();
    if (replaceFiles) {
      await uploadGameFiles(uploadId, gameFiles, editGameStatus);
    }
    await uploadGamePoster(uploadId, posterFile, editGameStatus);

    editGameStatus.textContent = "Updating game...";
    const result = await readApiResponse(await fetch("/games/edit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        uploadId,
        gameId: game.id,
        replaceFiles,
        entryPoint: replaceFiles ? entryPoint : "",
      }),
    }));
    activeGameUploadId = null;

    let refreshWarning = "";
    try {
      await refreshGameCatalog();
    } catch (error) {
      console.error("Game was updated but the carousel could not refresh:", error);
      refreshWarning = " The game list could not refresh; reload the launcher.";
    }

    editGameDialog.close();
    const cleanupWarning = result.warnings?.length
      ? " Some temporary files could not be cleaned up; check the launcher log."
      : "";
    showToast(`Updated "${game.name}".${refreshWarning}${cleanupWarning}`);
  } catch (error) {
    console.error("Could not update game:", error);
    editGameStatus.textContent = `Could not update game: ${error.message}`;
    await cancelActiveUpload();
  } finally {
    gameUploadInProgress = false;
    editGameSubmit.disabled = false;
    editGameCancel.disabled = false;
  }
});

/* ============================================================
   INIT
   ============================================================ */

window.addEventListener("load", () => {
  /*
       Set logo mode
    */

  document.getElementById("app").classList.add("logo-mode-" + LOGO_MODE);

  refreshGameCatalog()
    .catch((error) => {
      console.error("Could not load the game catalog:", error);
      document.querySelector(".carousel-hint").textContent =
        "Could not load games. Check the launcher server.";
      renderGames([]);
    });

  requestAnimationFrame(pollGamepad);
});
