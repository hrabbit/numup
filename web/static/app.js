(() => {
  const OP_SYMBOL = { '+': '+', '-': '−', '*': '×', '/': '÷' };
  const OP_CLASS = { '+': 'op-plus', '-': 'op-minus', '*': 'op-mul', '/': 'op-div' };

  const state = {
    token: localStorage.getItem('numup_token') || null,
    user: null,
    roomId: null,
    room: null,
    eventSource: null,
    equationCardIds: [],
    cycleDiscardIds: new Set(),
    clockInterval: null,
    clockAnchorMs: 0,
    clockAnchorLeft: 0,
    lastRoundKey: null,
  };

  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function showToast(msg, isError = false) {
    const el = $('toast');
    el.textContent = msg;
    el.className = isError ? 'toast error' : 'toast';
    el.hidden = false;
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => { el.hidden = true; }, 3400);
  }

  async function api(path, method = 'GET', body = null) {
    const headers = { 'Content-Type': 'application/json' };
    if (state.token) headers['Authorization'] = `Bearer ${state.token}`;
    const res = await fetch(path, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function showView(viewId) {
    for (const id of ['viewAuth', 'viewHub', 'viewLobby', 'viewGame']) {
      $(id).hidden = id !== viewId;
    }
    $('userBar').hidden = !state.user;
    $('btnLeaveRoom').hidden = !state.roomId;
    $('btnAbandonRoom').hidden = !state.roomId;
    if (state.user) {
      $('userPill').textContent = `${state.user.display_name} (${state.user.games_won}W / ${state.user.games_played}G)`;
    }
  }

  // ---- Card Rendering Helper ----
  function createCardEl(card, opts = {}) {
    const el = document.createElement('div');
    const isOp = card.type === 'OP';
    const valStr = isOp ? (OP_SYMBOL[card.value] || card.value) : String(card.value);
    el.className = 'play-card' + (isOp ? ` ${OP_CLASS[card.value] || ''}` : '');
    if (opts.draggable) {
      el.classList.add('draggable');
      el.draggable = true;
    }
    if (opts.selectedCycle) el.classList.add('selected-cycle');
    if (opts.legalDrop) el.classList.add('legal-drop');

    const needsUnderline = !isOp && (valStr === '6' || valStr === '9');
    el.innerHTML = `
      <span class="card-corner-tl ${needsUnderline ? 'underlined' : ''}">${valStr}</span>
      <span class="card-main ${needsUnderline ? 'underlined' : ''}">${valStr}</span>
      <span class="card-corner-br ${needsUnderline ? 'underlined' : ''}">${valStr}</span>
      <span class="card-tag">${isOp ? 'OP' : 'NUMUP'}</span>
    `;
    if (opts.stackDepth && opts.stackDepth > 1) {
      const b = document.createElement('span');
      b.className = 'stack-badge';
      b.textContent = `×${opts.stackDepth}`;
      el.appendChild(b);
    }
    return el;
  }

  // ---- Client-side Live Equation Total Evaluator (Web No-Paper Mode) ----
  function evaluatePreview(cards, divRule) {
    if (!cards.length) {
      return { expr: 'Drag cards from your hand below to build your equation', value: '—', delta: 'Add cards', cls: '' };
    }
    if (cards[0].type !== 'N' || cards[cards.length - 1].type !== 'N') {
      return { expr: 'Equation incomplete', value: '?', delta: 'Start & end with Number', cls: 'invalid' };
    }
    const operands = [];
    const ops = [];
    let digits = [];
    for (const c of cards) {
      if (c.type === 'N') digits.push(Number(c.value));
      else {
        if (!digits.length) return { expr: 'Invalid layout', value: '?', delta: 'No adjacent Operators', cls: 'invalid' };
        if (digits.length > 1 && digits[0] === 0) return { expr: 'Invalid number', value: '?', delta: 'No leading 0 (e.g. 05)', cls: 'invalid' };
        operands.push(Number(digits.join('')));
        digits = [];
        ops.push(c.value);
      }
    }
    if (digits.length) {
      if (digits.length > 1 && digits[0] === 0) return { expr: 'Invalid number', value: '?', delta: 'No leading 0 (e.g. 05)', cls: 'invalid' };
      operands.push(Number(digits.join('')));
    }
    if (ops.length < 1) {
      return { expr: `${operands[0]}`, value: String(operands[0]), delta: 'Add an Operator', cls: 'invalid' };
    }

    const expr = operands.map((n, i) => i < ops.length ? `${n} ${OP_SYMBOL[ops[i]]}` : `${n}`).join(' ');

    // Strict BODMAS evaluation
    const terms = [operands[0]];
    const addOps = [];
    for (let i = 0; i < ops.length; i++) {
      const op = ops[i], rhs = operands[i + 1];
      if (op === '*') terms[terms.length - 1] *= rhs;
      else if (op === '/') {
        if (rhs === 0) return { expr, value: '✕', delta: 'Cannot ÷ 0', cls: 'invalid' };
        if (divRule === 'exact' && terms[terms.length - 1] % rhs !== 0) {
          return { expr, value: '✕', delta: 'Must divide evenly', cls: 'invalid' };
        }
        terms[terms.length - 1] /= rhs;
      } else {
        addOps.push(op);
        terms.push(rhs);
      }
    }
    let res = terms[0];
    for (let i = 0; i < addOps.length; i++) {
      res = addOps[i] === '+' ? res + terms[i + 1] : res - terms[i + 1];
    }
    const finalVal = divRule === 'round' ? Math.round(res) : res;
    const dist = Math.abs(finalVal - state.room.target);
    return {
      expr: `${expr} = ${finalVal}`,
      value: String(finalVal),
      delta: dist === 0 ? 'EXACT MATCH!' : `Off by ${dist}`,
      cls: dist === 0 ? 'exact' : 'valid',
    };
  }

  // ---- Auth Flow ----
  $('tabRegister').onclick = () => {
    $('tabRegister').classList.add('active');
    $('tabLogin').classList.remove('active');
    $('formRegister').hidden = false;
    $('formLogin').hidden = true;
  };
  $('tabLogin').onclick = () => {
    $('tabLogin').classList.add('active');
    $('tabRegister').classList.remove('active');
    $('formLogin').hidden = false;
    $('formRegister').hidden = true;
  };

  $('formRegister').onsubmit = async (e) => {
    e.preventDefault();
    try {
      const data = await api('/api/auth/register', 'POST', {
        username: $('regUsername').value,
        display_name: $('regDisplay').value || $('regUsername').value,
        password: $('regPassword').value,
      });
      state.token = data.token;
      state.user = data.user;
      localStorage.setItem('numup_token', data.token);
      showToast(`Welcome, ${state.user.display_name}!`);
      enterHub();
    } catch (err) { showToast(err.message, true); }
  };

  $('formLogin').onsubmit = async (e) => {
    e.preventDefault();
    try {
      const data = await api('/api/auth/login', 'POST', {
        username: $('loginUsername').value,
        password: $('loginPassword').value,
      });
      state.token = data.token;
      state.user = data.user;
      localStorage.setItem('numup_token', data.token);
      showToast(`Welcome back, ${state.user.display_name}!`);
      enterHub();
    } catch (err) { showToast(err.message, true); }
  };

  $('btnLogout').onclick = async () => {
    try {
      if (state.token) await api('/api/auth/logout', 'POST', {});
    } catch (_) {}
    disconnectRoom();
    state.token = null;
    state.user = null;
    localStorage.removeItem('numup_token');
    showView('viewAuth');
  };

  $('btnLeaveRoom').onclick = () => {
    disconnectRoom();
    enterHub();
  };

  $('btnAbandonRoom').onclick = async () => {
    if (!state.roomId) return;
    const isHost = state.room && state.room.host_id === state.room.viewer_id;
    const msg = isHost
      ? 'Abandon and close this room for all players?'
      : 'Abandon this room? (In an active game, an AI bot will take over your seat.)';
    if (!confirm(msg)) return;
    try {
      await api(`/api/rooms/${state.roomId}/abandon`, 'POST', {});
      disconnectRoom();
      showToast(isHost ? 'Room abandoned and closed.' : 'You left the room.');
      enterHub();
    } catch (err) { showToast(err.message, true); }
  };

  $('brandHome').onclick = () => {
    if (state.user) {
      disconnectRoom();
      enterHub();
    }
  };

  async function refreshUserProfile() {
    if (!state.token) return;
    try {
      const data = await api('/api/me');
      state.user = data.user;
      if (state.user) {
        $('userPill').textContent = `${state.user.display_name} (${state.user.games_won}W / ${state.user.games_played}G)`;
      }
    } catch (_) {}
  }

  // ---- Hub Flow ----
  async function enterHub() {
    showView('viewHub');
    await Promise.all([refreshUserProfile(), refreshRooms()]);
  }

  async function refreshRooms() {
    try {
      const data = await api('/api/rooms');
      const list = $('roomsList');
      list.innerHTML = '';
      if (!data.rooms.length) {
        list.innerHTML = '<p class="muted">No active rooms yet—create one on the left!</p>';
        return;
      }
      for (const r of data.rooms) {
        const div = document.createElement('div');
        div.className = 'room-card';
        const isHost = state.user && r.host_id === `u_${state.user.id}`;
        div.innerHTML = `
          <div class="room-card-info">
            <div class="room-card-title">
              <strong>${escapeHtml(r.name)}</strong>
              <span class="pill">${escapeHtml(r.room_id)}</span>
            </div>
            <div class="muted">${r.player_count}/${r.max_players} players &bull; ${escapeHtml(r.table_layout)} &bull; ${r.round_seconds > 0 ? `${r.round_seconds}s` : 'Unlimited'} &bull; ${escapeHtml(r.phase)}</div>
          </div>
          <div style="display:flex; gap:0.45rem; flex-shrink:0;">
            ${isHost ? '<button class="btn btn-danger btn-sm" data-abandon>Abandon</button>' : ''}
            <button class="btn btn-secondary btn-sm" data-join>Join</button>
          </div>
        `;
        div.querySelector('[data-join]').onclick = () => joinRoomById(r.room_id);
        const abBtn = div.querySelector('[data-abandon]');
        if (abBtn) {
          abBtn.onclick = async () => {
            if (!confirm(`Abandon and close "${r.name}"?`)) return;
            try {
              await api(`/api/rooms/${r.room_id}/abandon`, 'POST', {});
              showToast(`Abandoned "${r.name}".`);
              refreshRooms();
            } catch (err) { showToast(err.message, true); }
          };
        }
        list.appendChild(div);
      }
    } catch (err) { showToast(err.message, true); }
  }

  $('btnRefreshRooms').onclick = refreshRooms;

  $('formCreateRoom').onsubmit = async (e) => {
    e.preventDefault();
    try {
      const room = await api('/api/rooms', 'POST', {
        name: $('roomName').value,
        max_players: Number($('roomMaxPlayers').value),
        table_layout: $('roomLayout').value,
        round_seconds: Number($('roomTimer').value),
        replacement_seconds: Number($('roomReplTimer').value),
        target_score: Number($('roomTargetScore').value),
        division_rule: $('roomDivision').value,
        replacement_order: $('roomReplOrder').value,
        live_preview: $('roomLivePreview').checked,
      });
      connectToRoom(room.room_id, room);
    } catch (err) { showToast(err.message, true); }
  };

  $('btnJoinCode').onclick = () => {
    const code = $('joinCodeInput').value.trim().toUpperCase();
    if (code) joinRoomById(code);
  };

  async function joinRoomById(roomId) {
    try {
      const room = await api(`/api/rooms/${roomId}/join`, 'POST');
      connectToRoom(room.room_id, room);
    } catch (err) { showToast(err.message, true); }
  }

  // ---- SSE Room Sync ----
  function disconnectRoom() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    clearInterval(state.clockInterval);
    state.roomId = null;
    state.room = null;
    state.equationCardIds = [];
    state.cycleDiscardIds.clear();
  }

  function connectToRoom(roomId, initialState) {
    disconnectRoom();
    state.roomId = roomId;
    applyRoomState(initialState);

    const es = new EventSource(`/api/rooms/${roomId}/events?token=${encodeURIComponent(state.token)}`);
    es.onmessage = (ev) => {
      try {
        const next = JSON.parse(ev.data);
        if (next.abandoned) {
          disconnectRoom();
          showToast('This room was abandoned by the host.', true);
          enterHub();
          return;
        }
        applyRoomState(next);
      } catch (_) {}
    };
    es.onerror = () => {
      // EventSource reconnects automatically
    };
    state.eventSource = es;
  }

  function applyRoomState(room) {
    const prevPhase = state.room?.phase;
    state.room = room;
    const roundKey = `${room.phase}_${room.round_number}`;
    if (roundKey !== state.lastRoundKey) {
      state.lastRoundKey = roundKey;
      state.equationCardIds = [];
      state.cycleDiscardIds.clear();
    }

    if (room.phase === 'GAME_OVER' && prevPhase !== 'GAME_OVER') {
      refreshUserProfile();
    }

    if (room.phase === 'LOBBY') {
      clearInterval(state.clockInterval);
      renderLobby(room);
      showView('viewLobby');
    } else {
      renderGame(room);
      showView('viewGame');
      syncClock(room);
    }
  }

  // ---- Lobby Rendering ----
  function renderLobby(room) {
    $('lobbyRoomName').textContent = room.name;
    $('lobbyRoomCode').textContent = room.room_id;
    const s = room.settings;
    $('lobbySettingsPills').innerHTML = `
      <span class="pill">${s.table_layout}</span>
      <span class="pill">${s.round_seconds > 0 ? `${s.round_seconds}s Clock` : 'Unlimited Timer'}</span>
      <span class="pill">${s.replacement_seconds > 0 ? `Replace: ${s.replacement_seconds}s` : 'Replace: Unlimited'}</span>
      <span class="pill">First to ${s.target_score}</span>
      <span class="pill">Div: ${s.division_rule}</span>
      <span class="pill">${s.replacement_order === 'loser_last' ? 'Catch-Up Order' : 'Winner-Last Order'}</span>
    `;

    const isHost = room.host_id === room.viewer_id;
    const seats = $('lobbySeats');
    seats.innerHTML = '';

    for (let i = 0; i < s.max_players; i++) {
      const p = room.players[i];
      const div = document.createElement('div');
      if (p) {
        div.className = 'seat-card';
        div.innerHTML = `
          <div>
            <strong>${escapeHtml(p.name)}</strong>
            <div class="muted">${p.is_bot ? `AI • ${escapeHtml(p.skill_label)}` : (p.player_id === room.host_id ? 'Host' : 'Player')}</div>
          </div>
          ${isHost && p.is_bot ? `<button class="btn btn-ghost btn-sm" data-rm="${escapeHtml(p.player_id)}">Remove</button>` : ''}
        `;
        const rmBtn = div.querySelector('[data-rm]');
        if (rmBtn) {
          rmBtn.onclick = async () => {
            try {
              const updated = await api(`/api/rooms/${room.room_id}/remove-bot`, 'POST', { bot_id: p.player_id });
              applyRoomState(updated);
            } catch (err) { showToast(err.message, true); }
          };
        }
      } else {
        div.className = 'seat-card empty';
        div.textContent = `Seat ${i + 1} — Open`;
      }
      seats.appendChild(div);
    }

    $('hostLobbyControls').hidden = !isHost;
    $('waitingHostMsg').hidden = isHost;
    $('btnAddBot').disabled = room.players.length >= s.max_players;
    $('btnStartGame').disabled = room.players.length < 2;
  }

  $('btnAddBot').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/add-bot`, 'POST', {
        skill: $('botSkillSelect').value,
      });
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  $('btnStartGame').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/start`, 'POST');
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  // ---- Countdown Clock (SOLVING + configurable REPLACING timer) ----
  function syncClock(room) {
    clearInterval(state.clockInterval);
    const box = $('hudClockBox');
    const lbl = $('hudClock');
    if (
      (room.phase === 'SOLVING' && room.settings.round_seconds === 0) ||
      (room.phase === 'REPLACING' && room.settings.replacement_seconds === 0)
    ) {
      box.className = 'hud-item hud-clock';
      lbl.textContent = '∞';
      return;
    }
    const isTimedPhase = (room.phase === 'SOLVING' || room.phase === 'REPLACING');
    if (!isTimedPhase || room.time_left === null) {
      box.className = 'hud-item hud-clock';
      lbl.textContent = '--';
      return;
    }
    state.clockAnchorMs = performance.now();
    state.clockAnchorLeft = room.time_left;

    const warnAt = room.phase === 'REPLACING' ? 8 : 15;
    const dangerAt = room.phase === 'REPLACING' ? 5 : 8;

    const update = () => {
      const elapsed = (performance.now() - state.clockAnchorMs) / 1000;
      const rem = Math.max(0, state.clockAnchorLeft - elapsed);
      lbl.textContent = `${Math.ceil(rem)}s`;
      box.className = 'hud-item hud-clock' + (rem <= dangerAt ? ' danger' : rem <= warnAt ? ' warn' : '');
    };
    update();
    state.clockInterval = setInterval(update, 250);
  }

  // ---- Live Game Rendering ----
  function renderGame(room) {
    const me = room.players.find((p) => p.player_id === room.viewer_id);
    const myHand = me?.hand || [];
    const handById = Object.fromEntries(myHand.map((c) => [c.id, c]));

    // Prune any equationCardIds no longer in hand
    state.equationCardIds = state.equationCardIds.filter((id) => id in handById);

    $('hudRound').textContent = room.round_number;
    $('hudTarget').textContent = room.target !== null ? room.target : '--';
    $('hudDecks').textContent = `${room.decks.num_left}N / ${room.decks.op_left}O`;
    $('phaseBadge').textContent = room.phase;
    $('targetScoreLabel').textContent = `(First to ${room.settings.target_score})`;

    // 1. Table Cards (also drop targets during REPLACING!)
    const tableEl = $('tableCards');
    tableEl.innerHTML = '';
    const isMyReplace = room.phase === 'REPLACING' && room.active_replacer === room.viewer_id;

    for (const slot of room.table_slots) {
      const cardEl = createCardEl(slot.card, {
        stackDepth: slot.stack_depth,
        legalDrop: isMyReplace && slot.legal_target,
      });

      if (isMyReplace && slot.legal_target) {
        cardEl.title = 'Click or drop drawn card here to cover';
        cardEl.onclick = () => placeReplacementOnSlot(slot.index);
        cardEl.ondragover = (e) => {
          e.preventDefault();
          cardEl.classList.add('drag-over');
        };
        cardEl.ondragleave = () => cardEl.classList.remove('drag-over');
        cardEl.ondrop = (e) => {
          e.preventDefault();
          cardEl.classList.remove('drag-over');
          if (e.dataTransfer.getData('text/plain') === 'PENDING_DRAW') {
            placeReplacementOnSlot(slot.index);
          }
        };
      }
      tableEl.appendChild(cardEl);
    }

    $('tableHint').textContent = isMyReplace && room.pending_draw_card
      ? 'Drop your drawn card onto any green-highlighted slot above (or click the slot) to cover it.'
      : `Strict BODMAS/PEMDAS • Target = ${room.target}`;

    // 2. Toggle Phase Action Zones
    $('zoneSolving').hidden = room.phase !== 'SOLVING';
    $('zoneCycling').hidden = room.phase !== 'CYCLING';
    $('zoneReplacing').hidden = room.phase !== 'REPLACING';
    $('zoneGameOver').hidden = room.phase !== 'GAME_OVER';

    if (room.phase === 'SOLVING') {
      renderEquationBuilder(myHand, handById, me?.submitted);
    } else if (room.phase === 'CYCLING') {
      renderRoundResults($('roundResultsList'), room);
      const nSel = [...state.cycleDiscardIds].filter((id) => handById[id]?.type === 'N').length;
      const oSel = [...state.cycleDiscardIds].filter((id) => handById[id]?.type === 'OP').length;
      $('cycleCounts').textContent = myHand.length
        ? `Selected: ${nSel}/1 Number • ${oSel}/1 Operator`
        : 'No unused cards left — ready to refill!';
      $('btnConfirmCycle').disabled = !!me?.cycled_ready;
      $('btnConfirmCycle').textContent = me?.cycled_ready
        ? 'Waiting for other players…'
        : state.cycleDiscardIds.size > 0
          ? `Discard ${state.cycleDiscardIds.size} & Refill Hand`
          : 'Keep Remaining & Refill Hand';
    } else if (room.phase === 'REPLACING') {
      const activeP = room.players.find((p) => p.player_id === room.active_replacer);
      const replTimerTxt = room.settings.replacement_seconds > 0
        ? `${room.settings.replacement_seconds}s timer, auto-places if time runs out`
        : 'no timer — take your time';
      $('replaceStatusText').textContent = isMyReplace
        ? `Your turn! (${room.active_replacements_left} replacement${room.active_replacements_left > 1 ? 's' : ''} left — ${replTimerTxt})`
        : `Waiting for ${activeP ? activeP.name : 'player'} to replace a table card…`;
      $('myReplaceControls').hidden = !isMyReplace;

      if (isMyReplace) {
        const hasPending = !!room.pending_draw_card;
        $('drawPileButtons').hidden = hasPending;
        $('pendingDrawArea').hidden = !hasPending;
        if (hasPending) {
          const cont = $('pendingCardContainer');
          cont.innerHTML = '';
          const pCard = createCardEl(room.pending_draw_card, { draggable: true });
          pCard.ondragstart = (e) => {
            e.dataTransfer.setData('text/plain', 'PENDING_DRAW');
            pCard.classList.add('dragging');
          };
          pCard.ondragend = () => pCard.classList.remove('dragging');
          cont.appendChild(pCard);
        }
      }
    } else if (room.phase === 'GAME_OVER') {
      const winners = room.players.filter((p) => room.winner_ids.includes(p.player_id));
      const isHost = room.host_id === room.viewer_id;
      $('winnerBanner').textContent = `Winner: ${winners.map((w) => w.name).join(' & ')}!`;
      $('gameOverSubtext').textContent = isHost
        ? 'Start another game with the same table, return to the lobby, or quit to the foyer.'
        : 'Waiting for the host to start a rematch—or quit back to the foyer anytime.';
      renderRoundResults($('finalResultsList'), room);
      $('btnPlayAgain').hidden = !isHost;
      $('btnBackToLobby').hidden = !isHost;
    }

    // 3. Player Hand Tray
    renderHand(room, me);

    // 4. Sidebar Scoreboard + Log
    renderScoreboard(room);
    const logEl = $('activityLog');
    logEl.innerHTML = '';
    for (const msg of [...room.activity_log].reverse()) {
      const li = document.createElement('li');
      li.textContent = msg;
      logEl.appendChild(li);
    }
  }

  function insertOrMoveInEquation(cardId, targetIndex) {
    if (!cardId || cardId === 'PENDING_DRAW') return;
    const existingIdx = state.equationCardIds.indexOf(cardId);
    if (existingIdx !== -1) {
      state.equationCardIds.splice(existingIdx, 1);
      if (targetIndex > existingIdx) targetIndex -= 1;
    }
    const clamped = Math.max(0, Math.min(targetIndex, state.equationCardIds.length));
    state.equationCardIds.splice(clamped, 0, cardId);
    renderGame(state.room);
  }

  function renderEquationBuilder(myHand, handById, alreadySubmitted) {
    const dz = $('equationDropZone');
    dz.innerHTML = '';
    const stagedCards = state.equationCardIds.map((id) => handById[id]).filter(Boolean);

    if (alreadySubmitted) {
      dz.innerHTML = '<span class="drop-placeholder">Locked in! Waiting for other players or clock…</span>';
    } else if (!stagedCards.length) {
      dz.innerHTML = '<span class="drop-placeholder">Drop Number &amp; Operator cards here… Drag left/right to reorder, or drag back to your hand</span>';
    } else {
      stagedCards.forEach((c, idx) => {
        const el = createCardEl(c, { draggable: true });
        el.title = 'Drag left/right to reorder, drag to hand, or click to return';

        el.ondragstart = (e) => {
          e.dataTransfer.setData('text/plain', `EQ:${c.id}`);
          el.classList.add('dragging');
        };
        el.ondragend = () => el.classList.remove('dragging');

        el.ondragover = (e) => {
          e.preventDefault();
          e.stopPropagation();
          const rect = el.getBoundingClientRect();
          const isLeft = e.clientX < rect.left + rect.width / 2;
          el.classList.toggle('drop-before', isLeft);
          el.classList.toggle('drop-after', !isLeft);
        };
        el.ondragleave = () => {
          el.classList.remove('drop-before', 'drop-after');
        };
        el.ondrop = (e) => {
          e.preventDefault();
          e.stopPropagation();
          const rect = el.getBoundingClientRect();
          const isLeft = e.clientX < rect.left + rect.width / 2;
          el.classList.remove('drop-before', 'drop-after');
          const raw = e.dataTransfer.getData('text/plain');
          if (!raw || raw === 'PENDING_DRAW') return;
          const cid = raw.startsWith('EQ:') ? raw.slice(3) : raw;
          insertOrMoveInEquation(cid, isLeft ? idx : idx + 1);
        };

        el.onclick = () => {
          state.equationCardIds.splice(idx, 1);
          renderGame(state.room);
        };
        dz.appendChild(el);
      });
    }

    const prev = evaluatePreview(stagedCards, state.room.settings.division_rule);
    const isAllIn = myHand.length > 0 && stagedCards.length === myHand.length && (prev.cls === 'exact' || prev.cls === 'valid');
    $('livePreviewText').textContent = isAllIn
      ? `${prev.expr}  •  ALL-IN FULL HAND (+1 if win / −1 if miss)`
      : prev.expr;
    $('playerTotalValue').textContent = prev.value;
    $('playerTotalDelta').textContent = isAllIn ? `${prev.delta} • ALL-IN!` : prev.delta;
    $('playerTotalBox').className = 'player-total-hero' + (prev.cls ? ` ${prev.cls}` : '');

    $('btnClearEq').disabled = alreadySubmitted || !stagedCards.length;
    $('btnPassRound').disabled = alreadySubmitted;
    $('btnSubmitEq').disabled = alreadySubmitted || !stagedCards.length;
  }

  function renderHand(room, me) {
    const handEl = $('playerHand');
    handEl.innerHTML = '';
    const myHand = me?.hand || [];

    const inEq = new Set(state.equationCardIds);
    const canDragToEq = room.phase === 'SOLVING' && !me?.submitted;
    const canSelectCycle = room.phase === 'CYCLING' && !me?.cycled_ready;
    document.querySelector('.hand-tray').classList.toggle('cycling-active', canSelectCycle && myHand.length > 0);

    $('handTip').textContent = canDragToEq
      ? 'Drag cards to the Equation Builder (or click to add)'
      : canSelectCycle
        ? 'Click up to 1 Number and/or 1 Operator to cycle before refilling'
        : 'Inspect your hand to plan your table replacement';

    for (const c of myHand) {
      if (room.phase === 'SOLVING' && inEq.has(c.id)) continue;
      const el = createCardEl(c, {
        draggable: canDragToEq,
        selectedCycle: canSelectCycle && state.cycleDiscardIds.has(c.id),
      });

      if (canDragToEq) {
        el.ondragstart = (e) => {
          e.dataTransfer.setData('text/plain', c.id);
          el.classList.add('dragging');
        };
        el.ondragend = () => el.classList.remove('dragging');
        el.onclick = () => {
          state.equationCardIds.push(c.id);
          renderGame(state.room);
        };
      } else if (canSelectCycle) {
        el.style.cursor = 'pointer';
        el.onclick = () => {
          if (state.cycleDiscardIds.has(c.id)) {
            state.cycleDiscardIds.delete(c.id);
          } else {
            // Enforce max 1 N and max 1 OP selected for cycling
            for (const existingId of [...state.cycleDiscardIds]) {
              const ex = myHand.find((h) => h.id === existingId);
              if (ex && ex.type === c.type) state.cycleDiscardIds.delete(existingId);
            }
            state.cycleDiscardIds.add(c.id);
          }
          renderGame(state.room);
        };
      }

      handEl.appendChild(el);
    }
  }

  function renderRoundResults(container, room) {
    container.innerHTML = '';
    const sorted = [...room.players].sort((a, b) => (a.distance ?? 999999) - (b.distance ?? 999999));
    for (const p of sorted) {
      const row = document.createElement('div');
      const isExact = p.distance === 0;
      const isClosest = !isExact && p.last_round_points > 0;
      row.className = 'result-row' + (isExact ? ' exact' : isClosest ? ' closest' : '');
      let badge = '';
      if (p.last_round_points > 0) {
        badge = `<span class="pill">+${p.last_round_points} pts</span>`;
      } else if (p.last_round_points < 0) {
        badge = `<span class="pill pill-penalty">${p.last_round_points} pt</span>`;
      }
      const allInBadge = p.full_hand_delta === 1
        ? '<span class="pill pill-bonus">ALL-IN +1</span>'
        : p.full_hand_delta === -1
          ? '<span class="pill pill-penalty">ALL-IN −1</span>'
          : '';
      const timeoutBadge = p.timed_out ? '<span class="pill pill-penalty">TIME UP −1</span>' : '';
      const distTxt = p.distance === 0 ? 'EXACT!' : (p.distance !== null ? `off by ${p.distance}` : (p.timed_out ? 'timed out' : 'no answer'));
      row.innerHTML = `
        <div><strong>${escapeHtml(p.name)}</strong> <span class="muted">(${escapeHtml(distTxt)})</span></div>
        <div style="display:flex; align-items:center; gap:0.35rem; flex-wrap:wrap; justify-content:flex-end;">
          <code>${escapeHtml(p.equation || 'Passed')}</code> ${allInBadge} ${timeoutBadge} ${badge}
        </div>
      `;
      container.appendChild(row);
    }
  }

  function renderScoreboard(room) {
    const sb = $('scoreboardList');
    sb.innerHTML = '';
    const sorted = [...room.players].sort((a, b) => b.score - a.score);
    for (const p of sorted) {
      const pct = Math.min(100, Math.round((p.score / room.settings.target_score) * 100));
      const status = room.phase === 'SOLVING'
        ? (p.submitted ? '✓ Locked' : 'Thinking…')
        : (room.phase === 'REPLACING' && room.active_replacer === p.player_id ? 'Replacing…' : '');
      const row = document.createElement('div');
      row.className = 'score-row';
      row.innerHTML = `
        <div style="flex:1;">
          <div style="display:flex; justify-content:space-between;">
            <strong>${escapeHtml(p.name)} ${p.is_bot ? `<span class="muted">(${escapeHtml(p.skill)})</span>` : ''}</strong>
            <strong>${p.score} pts</strong>
          </div>
          <div class="score-bar-wrap"><div class="score-bar-fill" style="width:${pct}%"></div></div>
          ${status ? `<div class="muted" style="font-size:0.75rem; margin-top:2px;">${escapeHtml(status)}</div>` : ''}
        </div>
      `;
      sb.appendChild(row);
    }
  }

  // ---- Drag & Drop Handlers for Equation Builder & Return-to-Hand ----
  const eqZone = $('equationDropZone');
  eqZone.ondragover = (e) => {
    e.preventDefault();
    eqZone.classList.add('drag-over');
  };
  eqZone.ondragleave = () => eqZone.classList.remove('drag-over');
  eqZone.ondrop = (e) => {
    e.preventDefault();
    eqZone.classList.remove('drag-over');
    const raw = e.dataTransfer.getData('text/plain');
    if (!raw || raw === 'PENDING_DRAW') return;
    const cid = raw.startsWith('EQ:') ? raw.slice(3) : raw;
    insertOrMoveInEquation(cid, state.equationCardIds.length);
  };

  // Allow dragging cards from the Equation Builder back into the Hand Tray
  const handTray = document.querySelector('.hand-tray');
  handTray.ondragover = (e) => {
    if (state.room?.phase !== 'SOLVING') return;
    e.preventDefault();
    handTray.classList.add('drag-over');
  };
  handTray.ondragleave = () => handTray.classList.remove('drag-over');
  handTray.ondrop = (e) => {
    e.preventDefault();
    handTray.classList.remove('drag-over');
    const raw = e.dataTransfer.getData('text/plain');
    if (raw && raw.startsWith('EQ:')) {
      const cid = raw.slice(3);
      const idx = state.equationCardIds.indexOf(cid);
      if (idx !== -1) {
        state.equationCardIds.splice(idx, 1);
        renderGame(state.room);
      }
    }
  };

  $('btnClearEq').onclick = () => {
    state.equationCardIds = [];
    renderGame(state.room);
  };

  $('btnPassRound').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/submit`, 'POST', { pass: true });
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  $('btnSubmitEq').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/submit`, 'POST', {
        card_ids: state.equationCardIds,
      });
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  $('btnConfirmCycle').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/cycle`, 'POST', {
        discard_card_ids: [...state.cycleDiscardIds],
      });
      state.cycleDiscardIds.clear();
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  $('btnDrawNum').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/draw-replacement`, 'POST', { pile_type: 'N' });
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  $('btnDrawOp').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/draw-replacement`, 'POST', { pile_type: 'OP' });
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  async function placeReplacementOnSlot(slotIndex) {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/place-replacement`, 'POST', { slot_index: slotIndex });
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  }

  $('btnBackToLobby').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/lobby`, 'POST');
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  $('btnPlayAgain').onclick = async () => {
    try {
      const updated = await api(`/api/rooms/${state.roomId}/start`, 'POST');
      applyRoomState(updated);
    } catch (err) { showToast(err.message, true); }
  };

  $('btnQuitToFoyer').onclick = () => {
    disconnectRoom();
    enterHub();
  };

  // ---- Boot ----
  (async function init() {
    if (state.token) {
      try {
        const data = await api('/api/me');
        state.user = data.user;
        enterHub();
        return;
      } catch (_) {
        state.token = null;
        localStorage.removeItem('numup_token');
      }
    }
    showView('viewAuth');
  })();
})();
