/* The atlas is source text, never markup. All narration uses textContent. */
(() => {
    "use strict";
    const atlas = JSON.parse(document.getElementById("atlas").textContent);
    const start = "stargazer.server";
    const $ = id => document.getElementById(id);
    const neighbors = id => [...new Set([...atlas[id].imports, ...atlas[id].imported_by])].sort();
    const distances = new Map([[start, 0]]);
    for (const [id, distance] of distances) {
        for (const next of neighbors(id)) {
            if (!distances.has(next)) distances.set(next, distance + 1);
        }
    }
    const candidates = [...distances.keys()].filter(id => distances.get(id) >= 3);
    const target = candidates[Math.floor(Math.random() * candidates.length)];
    const sectors = [...new Set(Object.values(atlas).map(m => m.sector))].sort();
    const hue = sector => `hsl(${(sectors.indexOf(sector) * 137.508 + 205) % 360}, 75%, 70%)`;
    const nodes = new Map(Object.keys(atlas).map((id, i) => [id, {
        id, x: Math.cos(i * 2.4) * (40 + i * 2), y: Math.sin(i * 2.4) * (40 + i * 2)
    }]));
    const visited = new Set([start]);
    let current = start;
    let jumps = 0;
    let complete = false;
    let missionJumps = 0;
    let verdict = "";
    const witnesses = new Set();
    $("prologue").textContent = CIVILIZATION.prologue;
    let nearby = new Set(neighbors(current));
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const graph = ForceGraph()($("map"))
        .backgroundColor("#00000000")
        .nodeLabel(node => node.id)
        .linkWidth(0.65)
        .linkColor(link => {
            const a = link.source.id, b = link.target.id;
            if (a === current || b === current) return "rgba(151,182,224,0.26)";
            return "rgba(151,182,224,0.055)";
        })
        .nodeCanvasObject((node, ctx, scale) => {
            const docked = node.id === current;
            const known = visited.has(node.id);
            ctx.globalAlpha = docked ? 1 : nearby.has(node.id) ? (known ? 0.9 : 0.3) : 0.15;
            const r = docked ? 4 : known ? 2.8 : 1.6;
            const color = hue(atlas[node.id].sector);
            ctx.shadowColor = color;
            ctx.shadowBlur = docked ? 20 : 10;
            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(node.x, node.y, r, 0, Math.PI * 2);
            ctx.fill();
            ctx.shadowBlur = 0;
            if (docked) {
                ctx.strokeStyle = color;
                ctx.lineWidth = 0.6;
                ctx.beginPath();
                ctx.arc(node.x, node.y, 7, 0, Math.PI * 2);
                ctx.stroke();
            }
            if (known) {
                ctx.font = `${10 / scale}px system-ui`;
                ctx.fillText(node.id.replace(/^stargazer\./, ""), node.x + r + 3, node.y + 3 / scale);
            }
            ctx.globalAlpha = 1;
        })
        .onNodeClick(node => { if (nearby.has(node.id)) jump(node.id); })
        .cooldownTicks(0);
    graph.d3Force("charge").strength(-160);
    graph.d3Force("link").distance(85);

    function fly() {
        const node = nodes.get(current);
        graph.centerAt(node.x, node.y, motion.matches ? 0 : 600);
        graph.zoom(1.65, motion.matches ? 0 : 600);
    }

    function chart() {
        nearby = new Set(neighbors(current));
        const visible = new Set([...visited, ...nearby]);
        const links = [];
        for (const source of visible) {
            for (const target of atlas[source].imports) {
                if (visible.has(target) && (visited.has(source) || visited.has(target))) {
                    links.push({source, target});
                }
            }
        }
        graph.graphData({nodes: [...visible].map(id => nodes.get(id)), links});
        // Settle off-screen: reduced motion also freezes the force simulation,
        // while jumps retain the same coordinates for already charted systems.
        for (const node of nodes.values()) {
            if (!visited.has(node.id)) { node.fx = undefined; node.fy = undefined; }
        }
        for (let i = 0; i < 100; i++) {
            graph.d3Force("charge")(0.4);
            graph.d3Force("link")(0.4);
            for (const node of graph.graphData().nodes) {
                if (!visited.has(node.id)) {
                    node.x += (node.vx || 0) * 0.1;
                    node.y += (node.vy || 0) * 0.1;
                    node.vx = node.vy = 0;
                }
            }
        }
        for (const node of graph.graphData().nodes) { node.fx = node.x; node.fy = node.y; }
        $("sectors").replaceChildren();
        for (const sector of sectors.filter(s => [...visible].some(id => atlas[id].sector === s))) {
            const label = document.createElement("span");
            label.textContent = `✦ ${sector}`;
            label.style.color = hue(sector);
            $("sectors").append(label);
        }
        fly();
    }

    function choice(host, title, summary, action) {
        const button = document.createElement("button");
        button.append(document.createTextNode(title));
        if (summary) {
            const small = document.createElement("small");
            small.textContent = summary;
            button.append(small);
        }
        button.onclick = action;
        host.append(button);
    }

    function lanes(host, ids, direction) {
        host.replaceChildren();
        for (const id of ids) {
            choice(host, id, `${direction} · ${visited.has(id) ? "charted" : "uncharted"}`, () => jump(id));
        }
        if (!ids.length) {
            const empty = document.createElement("p");
            empty.className = "empty";
            empty.textContent = "No lanes in this direction.";
            host.append(empty);
        }
    }

    function render() {
        const module = atlas[current];
        $("stats").textContent = `${visited.size} systems · ${jumps} jumps · ${witnesses.size} voices`;
        const [district, atmosphere, conflict] = CIVILIZATION.district(current);
        $("district").textContent = district;
        $("atmosphere").textContent = atmosphere;
        $("conflict").textContent = conflict;
        $("system").textContent = current;
        $("sector").textContent = `${module.sector} sector · docked`;
        $("sector").style.color = hue(module.sector);
        const [first, ...rest] = module.docstring.split("\n");
        $("heading").textContent = first.replace(/^###\s*/, "") || "An uncharted system";
        $("narration").textContent = rest.join("\n").trim();
        $("mission").textContent = verdict || (target
            ? complete
                ? `Manifest recovered at ${target} in ${missionJumps} jumps. Shortest course: ${distances.get(target)}. Read the testimonies, then decide whose future your signal serves.`
                : `The missing manifest · an intern hid its signal at ${target}, at least 3 jumps from your dock. The Synod wants it sealed. The holds want their missing remembered. Follow the lanes; scan inhabitants for testimony.`
            : "No distant manifest signal in this atlas. Visit the districts and hear their inhabitants.");
        $("mission").classList.toggle("complete", Boolean(verdict));
        $("decision").hidden = !complete || Boolean(verdict);
        $("verdicts").replaceChildren();
        if (complete && !verdict) {
            choice($("verdicts"), "Return it under the Synod’s seal", "Keep the habitat supplied; entrust the names to the rulers who spent them.", () => resolve("seal"));
            choice($("verdicts"), "Broadcast it to every hold", "Give the typed and untyped the same public record; risk the Synod’s reprisals.", () => resolve("broadcast"));
        }
        lanes($("outbound"), module.imports, "Outbound");
        lanes($("inbound"), module.imported_by, "Inbound");
        $("planets").replaceChildren();
        $("scan").hidden = true;
        for (const planet of module.planets) {
            choice($("planets"), `◎ Hail ${planet.name}`, CIVILIZATION.voices[planet.role][0], () => {
                $("scan").hidden = false;
                const [identity, defaultVoice] = CIVILIZATION.voices[planet.role];
                const witness = `${current}.${planet.name}`;
                const voice = CIVILIZATION.testimonies[witness] || defaultVoice;
                $("identity").textContent = `${planet.name} · ${identity}`;
                $("voice").textContent = `“${voice}”`;
                if (!witnesses.has(witness)) {
                    const entry = document.createElement("li");
                    entry.textContent = `${witness} · ${identity}: “${voice}”`;
                    $("log").append(entry);
                    witnesses.add(witness);
                }
                $("stats").textContent = `${visited.size} systems · ${jumps} jumps · ${witnesses.size} voices`;
                $("signature").textContent = planet.signature;
                $("planet-doc").textContent = planet.docstring || "No recorded description.";
                $("scan").scrollIntoView({block: "nearest", behavior: "instant"});
            });
        }
        if (!module.planets.length) $("planets").textContent = "No inhabitants on the register. The empty entry is no proof that nobody lives here.";
    }

    function resolve(channel) {
        if (!complete || verdict) return;
        verdict = channel === "seal"
            ? "The sealed peace · The Synod thanks you. Supply ships depart on time. In the holds, families wait for a list that never appears. An intern’s promotion arrives with a vow of silence. The lights stay on; the debt stays hidden."
            : "The open manifest · Typed and untyped names cross the same sky. The holds begin reading them aloud together. Task officers receive orders to cut the broadcast; one hesitates. In a notebook lab, a scientist starts designing a Workflow the Synod has not blessed. The reprisals have not yet come.";
        verdict += witnesses.size >= 3
            ? ` Your log preserves ${witnesses.size} witnesses alongside the names. Someone will know why you chose.`
            : " Your log holds few witnesses. The people who inherit this decision will have to supply the missing voices.";
        const entry = document.createElement("li");
        entry.textContent = verdict;
        $("log").append(entry);
        render();
    }

    function jump(id) {
        if (!nearby.has(id)) return;
        const from = current;
        current = id;
        visited.add(id);
        jumps++;
        if (id === target && !complete) { complete = true; missionJumps = jumps; }
        const entry = document.createElement("li");
        entry.textContent = `${from} → ${id} · ${CIVILIZATION.district(id)[0]}`;
        $("log").append(entry);
        render();
        chart();
        $("mission").scrollIntoView({block: "nearest", behavior: "instant"});
    }

    const dock = document.createElement("li");
    dock.textContent = `Docked at ${start}`;
    $("log").append(dock);
    new ResizeObserver(() => {
        graph.width($("map").clientWidth).height($("map").clientHeight);
    }).observe($("map"));
    motion.addEventListener("change", fly);
    render();
    chart();
})();
