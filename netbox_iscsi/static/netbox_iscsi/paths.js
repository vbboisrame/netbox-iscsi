/* Path diagram of a LUN: shows one host at a time and simulates failures in the browser. Nothing is saved. */
(() => {
  const root = document.getElementById('iscsi-paths');
  const source = document.getElementById('iscsi-paths-data');
  if (!root || !source || root.childElementCount) return;
  const data = JSON.parse(source.textContent);
  const text = data.text;
  const down = new Set();
  let current = 0;

  const fill = (template, values) => template.replace(/{(\w+)}/g, (_, key) => values[key]);
  const el = (tag, className, ...children) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...children.filter((c) => c !== null));
    if (tag === 'button') node.type = 'button';
    return node;
  };
  const toggle = (key, className, ...children) => {
    const node = el('button', className + (down.has(key) ? ' down' : ''), ...children);
    node.setAttribute('aria-pressed', down.has(key));
    node.dataset.key = key;
    node.onclick = () => {
      // The same port can show on several rows: keep the focus on the one that was clicked
      const position = [...root.querySelectorAll(`[data-key="${key}"]`)].indexOf(node);
      down.has(key) ? down.delete(key) : down.add(key);
      draw(key, position);
    };
    return node;
  };
  const note = (key, label) => el('small', '', down.has(key) ? text.down : label);
  const alive = (row) => ![row.nic_key, row.port_key, row.t_port_key, row.portal_key, 'target', ...row.switches.map((s) => s.key)].some((k) => down.has(k));

  function wires(rows, label) {
    return el('div', 'iscsi-wires', ...rows.map((row) => {
      const wire = el('div', 'iscsi-wire' + (alive(row) ? '' : ' down'), label(row) || '\u00a0');
      wire.style.setProperty('--c', `var(--c${row.color})`);
      wire.title = row.vlan_name;
      return wire;
    }));
  }

  // Consecutive rows that share a key are drawn as one block
  function blocks(rows, key) {
    const groups = [];
    for (const row of rows) {
      const last = groups[groups.length - 1];
      if (last && key(last[0]) === key(row)) last.push(row); else groups.push([row]);
    }
    return groups;
  }

  function hostBox(host) {
    const box = el('div', 'iscsi-box iscsi-host', el('div', 'iscsi-head', el('strong', '', host.name), el('small', 'text-secondary', text.initiator)));
    for (const rows of blocks(host.rows, (r) => r.nic_key)) {
      const key = rows[0].nic_key;
      box.append(el('div', 'iscsi-nic',
        toggle(key, '', el('strong', '', rows[0].nic), note(key, fill(text.paths, { n: rows.length }))),
        el('div', '', ...rows.map((r) => el('div', 'iscsi-row', r.interface, el('small', 'text-secondary', r.ip))))));
    }
    return box;
  }

  const port = (key, name) => {
    if (!key) return el('span', '', '–');
    const node = toggle(key, '', name);
    node.title = name;
    return node;
  };
  const ports = (row) => el('div', 'iscsi-row iscsi-ports',
    ...(row.switches.length ? [port(row.port_key, row.port), port(row.t_port_key, row.t_port)] : [el('span', 'text-secondary', text.no_cable)]));

  function switchBox(host) {
    const all = new Map(host.rows.flatMap((r) => r.switches.map((s) => [s.key, s.name])));
    const single = all.size === 1 && host.rows.every((r) => r.switches.length === 1);
    const paths = fill(text.paths, { n: host.rows.length });
    const [key, name] = [...all][0] || [];
    const head = single ? toggle(key, 'iscsi-head', el('strong', '', name), note(key, paths))
      : el('div', 'iscsi-head', el('strong', '', text.switches), el('small', 'text-secondary', paths));
    if (single) return el('div', 'iscsi-box iscsi-switch', head, ...host.rows.map(ports));
    return el('div', 'iscsi-box iscsi-switch', head, ...blocks(host.rows, (r) => r.switches.map((s) => s.key).join()).map((rows) => el('div', 'iscsi-nic',
      el('div', 'iscsi-names', ...rows[0].switches.map((s) => toggle(s.key, '', el('strong', '', s.name)))),
      el('div', '', ...rows.map(ports)))));
  }

  function targetBox(host) {
    return el('div', 'iscsi-box iscsi-target', toggle('target', 'iscsi-head', el('strong', '', data.target), note('target', text.target)),
      ...host.rows.map((r) => toggle(r.portal_key, 'iscsi-row', r.t_interface || r.portal, note(r.portal_key, r.portal))));
  }

  function result(counts) {
    const total = data.hosts.map((h) => h.rows.length);
    const lost = data.hosts.filter((h, i) => total[i] && !counts[i]).map((h) => h.name);
    const left = data.hosts.map((h, i) => ({ name: h.name, n: counts[i], total: total[i] })).filter((h) => h.n && h.n < h.total);
    let title = text.all_ok, detail = text.hint;
    if (down.size && !counts.some(Boolean)) { title = text.none; detail = fill(text.none_detail, { n: data.machines }); }
    else if (lost.length) { title = fill(text.host_lost, { names: lost.join(', ') }); detail = text.host_lost_detail; }
    else if (left.length) { title = text.degraded; detail = left.map((h) => fill(text.left, h)).join(' · '); }
    const box = el('div', 'iscsi-result' + (lost.length ? ' lost' : ''), el('div', '', el('strong', '', title), el('div', 'text-secondary', detail)));
    box.setAttribute('role', 'status');
    if (down.size) {
      const reset = el('button', '', text.reset);
      reset.onclick = () => { down.clear(); draw(); };
      box.append(reset);
    }
    return box;
  }

  function draw(focus, position = 0) {
    const scroll = root.querySelector('.iscsi-scroll')?.scrollLeft || 0;
    const host = data.hosts[current];
    const counts = data.hosts.map((h) => h.rows.filter(alive).length);
    const picker = el('div', 'iscsi-hosts', ...data.hosts.map((h, i) => {
      const full = h.rows.length && counts[i] === h.rows.length;
      const button = el('button', '', h.name, el('b', full ? 'text-success' : 'text-danger', `${counts[i]}/${h.rows.length}`));
      button.setAttribute('aria-pressed', i === current);
      button.dataset.key = `host${i}`;
      button.onclick = () => { current = i; draw(`host${i}`); };
      return button;
    }));
    const diagram = host.rows.length
      ? el('div', 'iscsi-diagram', hostBox(host), wires(host.rows, (r) => [r.vlan, r.speed].filter(Boolean).join(' · ')), switchBox(host), wires(host.rows, (r) => r.t_speed), targetBox(host))
      : el('div', 'text-secondary', text.empty);
    if (diagram.querySelector('.iscsi-names')) diagram.classList.add('several');
    root.replaceChildren(picker, el('div', 'iscsi-scroll', diagram), result(counts));
    root.querySelector('.iscsi-scroll').scrollLeft = scroll;
    if (focus) root.querySelectorAll(`[data-key="${focus}"]`)[position]?.focus({ preventScroll: true });
  }
  draw();
})();
