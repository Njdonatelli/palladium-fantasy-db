import { useEffect, useRef, useState } from 'react';
import {
  forceCenter,
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
  type Simulation,
  type SimulationLinkDatum,
  type SimulationNodeDatum,
} from 'd3-force';
import type { WikiGraphEdge, WikiGraphNode, WikiSubjectGroup } from '../types/compendium';
import { edgeKey } from '../utils/wikiGraph';

export type GraphColorMode = 'group' | 'domain' | 'edition' | 'inconsistency';

interface SimNode extends SimulationNodeDatum {
  id: string;
  data: WikiGraphNode;
  radius: number;
  color: string;
}

interface SimLink extends SimulationLinkDatum<SimNode> {
  sourceId: string;
  targetId: string;
  relation: string;
  isFirstLink: boolean;
}

export interface ForceGraphCanvasProps {
  nodes: WikiGraphNode[];
  edges: WikiGraphEdge[];
  subjectGroups: WikiSubjectGroup[];
  colorMode: GraphColorMode;
  selectedNodeId: string | null;
  focusNodeId?: string | null;
  focusSeq?: number;
  highlightedPathIds?: string[];
  highlightedEdgeKeys?: Set<string>;
  repelStrength?: number;
  linkDistance?: number;
  showArrows?: boolean;
  compact?: boolean;
  height?: number;
  onSelectNode: (node: WikiGraphNode | null) => void;
  onDoubleClickNode?: (node: WikiGraphNode) => void;
}

const DOMAIN_COLORS: Record<string, string> = {
  occs: '#155e63',
  races: '#1d6644',
  creatures: '#4d7c0f',
  spells: '#6d28d9',
  psionics: '#0369a1',
  skills: '#0f766e',
  items: '#b45309',
  deities: '#991b1b',
  locations: '#9a3412',
  rules: '#334155',
};

function getNodeColor(
  node: WikiGraphNode,
  colorMode: GraphColorMode,
  groupColorMap: Map<string, string>,
): string {
  if (colorMode === 'domain') {
    return DOMAIN_COLORS[node.entity_type] ?? '#475569';
  }
  if (colorMode === 'edition') {
    if (node.edition === '2e') return '#155e63';
    if (node.edition === '1e_revised') return '#b45309';
    return '#9a3412';
  }
  if (colorMode === 'inconsistency') {
    if (node.inconsistency_count > 0) return '#b91c1c';
    if (node.megaverse_leak_flag === 1) return '#d97706';
    return '#94a3b8';
  }
  return groupColorMap.get(node.group) ?? '#155e63';
}

function computeNodeRadius(node: WikiGraphNode, compact: boolean): number {
  const base = compact ? 5.5 : 3.4;
  const scale = compact ? 1.8 : 1.55;
  return Math.min(compact ? 14 : 15, base + Math.log1p(Math.max(0, node.degree)) * scale);
}

export function ForceGraphCanvas({
  nodes,
  edges,
  subjectGroups,
  colorMode,
  selectedNodeId,
  focusNodeId,
  focusSeq = 0,
  highlightedPathIds = [],
  highlightedEdgeKeys,
  repelStrength = -95,
  linkDistance = 42,
  showArrows = true,
  compact = false,
  height,
  onSelectNode,
  onDoubleClickNode,
}: ForceGraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const simRef = useRef<Simulation<SimNode, SimLink> | null>(null);
  const simNodesRef = useRef<SimNode[]>([]);
  const simLinksRef = useRef<SimLink[]>([]);
  const adjRef = useRef<Map<string, Set<string>>>(new Map());

  const transformRef = useRef<{ x: number; y: number; k: number }>({ x: 0, y: 0, k: 1 });
  const hoveredRef = useRef<SimNode | null>(null);
  const draggingNodeRef = useRef<SimNode | null>(null);
  const panningRef = useRef<{ startX: number; startY: number; origX: number; origY: number } | null>(null);
  const pointerMovedRef = useRef(false);
  const rafRef = useRef<number | null>(null);

  const [tooltip, setTooltip] = useState<{
    node: WikiGraphNode;
    x: number;
    y: number;
  } | null>(null);

  // Keep latest props accessible inside imperative canvas draw loop
  const propsRef = useRef({
    selectedNodeId,
    highlightedPathIds,
    highlightedEdgeKeys,
    showArrows,
    compact,
    onSelectNode,
    onDoubleClickNode,
  });
  propsRef.current = {
    selectedNodeId,
    highlightedPathIds,
    highlightedEdgeKeys,
    showArrows,
    compact,
    onSelectNode,
    onDoubleClickNode,
  };

  // Draw helper
  const drawRef = useRef<() => void>(() => {});
  drawRef.current = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const w = canvas.width / dpr;
    const h = canvas.height / dpr;
    const { x: tx, y: ty, k } = transformRef.current;

    const {
      selectedNodeId: selId,
      highlightedPathIds: pathIds,
      highlightedEdgeKeys: hlEdges,
      showArrows: arrows,
      compact: isCompact,
    } = propsRef.current;

    const hovered = hoveredRef.current;
    const activeId = hovered?.id ?? selId;
    const activeNeighbors = activeId ? adjRef.current.get(activeId) : null;
    const pathSet = pathIds.length > 0 ? new Set(pathIds) : null;
    const pathOrder = new Map<string, number>();
    pathIds.forEach((id, idx) => {
      if (!pathOrder.has(id)) pathOrder.set(id, idx + 1);
    });

    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);

    // Subtle archival dot grid background
    ctx.fillStyle = isCompact ? '#f8f9f6' : '#f4f5f2';
    ctx.fillRect(0, 0, w, h);

    ctx.translate(w / 2 + tx, h / 2 + ty);
    ctx.scale(k, k);

    const simLinks = simLinksRef.current;
    const simNodes = simNodesRef.current;

    // 1. Draw Edges
    for (let i = 0; i < simLinks.length; i++) {
      const link = simLinks[i];
      const s = link.source as SimNode;
      const t = link.target as SimNode;
      if (s.x === undefined || s.y === undefined || t.x === undefined || t.y === undefined) continue;

      const ek = edgeKey(link.sourceId, link.targetId);
      const isPathEdge = Boolean(hlEdges && hlEdges.has(ek));
      const touchesActive = Boolean(activeId && (link.sourceId === activeId || link.targetId === activeId));

      if (isPathEdge) {
        ctx.strokeStyle = '#d97706';
        ctx.lineWidth = Math.max(2.2 / k, 1.8);
        ctx.globalAlpha = 0.96;
      } else if (touchesActive) {
        ctx.strokeStyle = link.isFirstLink ? '#155e63' : '#52605b';
        ctx.lineWidth = (link.isFirstLink ? 1.8 : 1.15) / Math.sqrt(k);
        ctx.globalAlpha = 0.85;
      } else if (pathSet || activeId) {
        ctx.strokeStyle = '#9aa6a0';
        ctx.lineWidth = 0.5 / Math.sqrt(k);
        ctx.globalAlpha = isCompact ? 0.16 : 0.08;
      } else {
        ctx.strokeStyle = link.isFirstLink ? '#7b9c9d' : '#b7c0b8';
        ctx.lineWidth = (link.isFirstLink ? 0.95 : 0.55) / Math.sqrt(k);
        ctx.globalAlpha = isCompact ? 0.55 : 0.34;
      }

      ctx.beginPath();
      ctx.moveTo(s.x, s.y);
      ctx.lineTo(t.x, t.y);
      ctx.stroke();

      // Directed arrowhead on highlighted path edges or active first-link edges
      if (arrows && (isPathEdge || (touchesActive && (link.isFirstLink || isCompact)))) {
        const dx = t.x - s.x;
        const dy = t.y - s.y;
        const dist = Math.hypot(dx, dy);
        if (dist > t.radius + 4) {
          const ux = dx / dist;
          const uy = dy / dist;
          const tipX = t.x - ux * (t.radius + 2);
          const tipY = t.y - uy * (t.radius + 2);
          const headLen = (isPathEdge ? 7.5 : 5) / Math.sqrt(k);
          ctx.fillStyle = isPathEdge ? '#d97706' : '#155e63';
          ctx.beginPath();
          ctx.moveTo(tipX, tipY);
          ctx.lineTo(tipX - ux * headLen - uy * (headLen * 0.45), tipY - uy * headLen + ux * (headLen * 0.45));
          ctx.lineTo(tipX - ux * headLen + uy * (headLen * 0.45), tipY - uy * headLen - ux * (headLen * 0.45));
          ctx.closePath();
          ctx.fill();
        }
      }
    }

    // 2. Draw Nodes
    for (let i = 0; i < simNodes.length; i++) {
      const n = simNodes[i];
      if (n.x === undefined || n.y === undefined) continue;

      const isSel = n.id === selId;
      const isHov = hovered?.id === n.id;
      const isOnPath = Boolean(pathSet && pathSet.has(n.id));
      const isNeighbor = Boolean(activeNeighbors && activeNeighbors.has(n.id));
      const dimmed = Boolean((activeId || pathSet) && !isSel && !isHov && !isOnPath && !isNeighbor);

      ctx.globalAlpha = dimmed ? 0.14 : 0.95;
      ctx.fillStyle = n.color;
      ctx.beginPath();
      ctx.arc(n.x, n.y, n.radius, 0, Math.PI * 2);
      ctx.fill();

      // Subtle inconsistency crimson halo
      if (n.data.inconsistency_count > 0 && !dimmed) {
        ctx.strokeStyle = '#b91c1c';
        ctx.lineWidth = 1.6 / Math.sqrt(k);
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.radius + 2.2 / Math.sqrt(k), 0, Math.PI * 2);
        ctx.stroke();
      }

      // Highlighted path / selection ring
      if (isSel || isHov || isOnPath) {
        ctx.globalAlpha = 1;
        ctx.strokeStyle = isOnPath ? '#d97706' : '#1a201e';
        ctx.lineWidth = (isSel ? 2.4 : 1.8) / Math.sqrt(k);
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.radius + 1.4 / Math.sqrt(k), 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    // 3. Draw Labels (Obsidian-style LOD: hubs + active + path + zoomed-in nodes)
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    const fontSize = Math.max(8.5, Math.min(13, 11 / Math.pow(k, 0.35)));
    ctx.font = `600 ${fontSize}px "Source Sans 3", system-ui, sans-serif`;

    for (let i = 0; i < simNodes.length; i++) {
      const n = simNodes[i];
      if (n.x === undefined || n.y === undefined) continue;

      const isSel = n.id === selId;
      const isHov = hovered?.id === n.id;
      const isOnPath = Boolean(pathSet && pathSet.has(n.id));
      const isNeighbor = Boolean(activeNeighbors && activeNeighbors.has(n.id));

      const showLabel =
        isSel ||
        isHov ||
        isOnPath ||
        (isCompact && (simNodes.length <= 28 || isNeighbor || n.data.degree >= 4)) ||
        (activeId && isNeighbor && (k >= 0.75 || n.data.degree >= 10)) ||
        (!activeId && !pathSet && ((k >= 2.2) || (k >= 1.25 && n.data.degree >= 8) || (n.data.degree >= 40)));

      if (!showLabel) continue;

      const stepNum = pathOrder.get(n.id);
      const rawLabel = n.data.name.length > 28 ? `${n.data.name.slice(0, 26)}…` : n.data.name;
      const label = stepNum ? `${stepNum}. ${rawLabel}` : rawLabel;

      ctx.globalAlpha = isSel || isHov || isOnPath ? 1 : 0.88;
      const ly = n.y + n.radius + 3 / Math.sqrt(k);
      // Halo stroke for contrast over edges
      ctx.lineWidth = 3 / Math.sqrt(k);
      ctx.strokeStyle = 'rgba(244, 245, 242, 0.92)';
      ctx.strokeText(label, n.x, ly);
      ctx.fillStyle = isOnPath ? '#92400e' : '#1a201e';
      ctx.fillText(label, n.x, ly);
    }

    ctx.restore();
  };

  const scheduleDraw = () => {
    if (rafRef.current === null) {
      rafRef.current = window.requestAnimationFrame(() => {
        rafRef.current = null;
        drawRef.current();
      });
    }
  };

  const fitGraphToViewport = () => {
    const list = simNodesRef.current;
    if (list.length === 0) return;
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const n of list) {
      if (n.x !== undefined && n.y !== undefined) {
        if (n.x < minX) minX = n.x;
        if (n.x > maxX) maxX = n.x;
        if (n.y < minY) minY = n.y;
        if (n.y > maxY) maxY = n.y;
      }
    }
    if (!Number.isFinite(minX) || !Number.isFinite(maxX)) return;
    const canvas = canvasRef.current;
    const cw = canvas ? canvas.clientWidth || 720 : 720;
    const ch = canvas ? canvas.clientHeight || 520 : 520;
    const spanX = Math.max(120, maxX - minX + 60);
    const spanY = Math.max(120, maxY - minY + 60);
    const maxFitK = compact ? 1.25 : list.length <= 120 ? 1.4 : 0.95;
    const fitK = Math.max(0.18, Math.min(maxFitK, Math.min(cw / spanX, ch / spanY) * 0.88));
    transformRef.current = {
      x: -((minX + maxX) / 2) * fitK,
      y: -((minY + maxY) / 2) * fitK,
      k: fitK,
    };
    scheduleDraw();
  };

  // Build / rebuild simulation when topology or physics parameters change
  useEffect(() => {
    const groupColorMap = new Map(subjectGroups.map((g) => [g.slug, g.color_hex]));
    const groupAngleMap = new Map<string, number>();
    subjectGroups.forEach((g, idx) => {
      groupAngleMap.set(g.slug, (idx / Math.max(1, subjectGroups.length)) * Math.PI * 2);
    });

    // Preserve previous positions across live auto-updates so the map doesn't jump wildly!
    const prevPos = new Map<string, { x: number; y: number }>();
    for (const old of simNodesRef.current) {
      if (old.x !== undefined && old.y !== undefined) {
        prevPos.set(old.id, { x: old.x, y: old.y });
      }
    }

    const sectorRadius = compact ? 70 : Math.min(340, 120 + Math.sqrt(nodes.length) * 5.2);
    const simNodes: SimNode[] = nodes.map((n, idx) => {
      const prev = prevPos.get(n.id);
      const angle = groupAngleMap.get(n.group) ?? (idx * 0.618 * Math.PI * 2);
      const jitter = ((idx * 7919) % 100) / 100;
      const r = compact && n.id === selectedNodeId ? 0 : sectorRadius * (0.45 + jitter * 0.7);
      const a = angle + (jitter - 0.5) * 0.75;
      return {
        id: n.id,
        data: n,
        radius: computeNodeRadius(n, compact),
        color: getNodeColor(n, colorMode, groupColorMap),
        x: prev ? prev.x : Math.cos(a) * r,
        y: prev ? prev.y : Math.sin(a) * r,
      };
    });

    const nodeById = new Map<string, SimNode>(simNodes.map((sn) => [sn.id, sn]));
    const adj = new Map<string, Set<string>>();
    const simLinks: SimLink[] = [];
    for (const e of edges) {
      if (!nodeById.has(e.source) || !nodeById.has(e.target)) continue;
      simLinks.push({
        source: e.source,
        target: e.target,
        sourceId: e.source,
        targetId: e.target,
        relation: e.relation,
        isFirstLink: e.is_first_link,
      });
      let sa = adj.get(e.source);
      if (!sa) {
        sa = new Set();
        adj.set(e.source, sa);
      }
      sa.add(e.target);
      let ta = adj.get(e.target);
      if (!ta) {
        ta = new Set();
        adj.set(e.target, ta);
      }
      ta.add(e.source);
    }

    simNodesRef.current = simNodes;
    simLinksRef.current = simLinks;
    adjRef.current = adj;

    const sim = forceSimulation<SimNode>(simNodes)
      .force(
        'link',
        forceLink<SimNode, SimLink>(simLinks)
          .id((d) => d.id)
          .distance(compact ? Math.max(46, linkDistance) : linkDistance)
          .strength((l) => (l.isFirstLink ? 0.5 : 0.2)),
      )
      .force(
        'charge',
        forceManyBody<SimNode>()
          .strength(compact ? repelStrength * 1.45 : repelStrength)
          .distanceMax(compact ? 260 : 340),
      )
      .force('center', forceCenter(0, 0))
      .force(
        'x',
        forceX<SimNode>((d) => {
          if (compact) return 0;
          const a = groupAngleMap.get(d.data.group) ?? 0;
          return Math.cos(a) * sectorRadius * 0.55;
        }).strength(compact ? 0.08 : 0.045),
      )
      .force(
        'y',
        forceY<SimNode>((d) => {
          if (compact) return 0;
          const a = groupAngleMap.get(d.data.group) ?? 0;
          return Math.sin(a) * sectorRadius * 0.55;
        }).strength(compact ? 0.08 : 0.045),
      )
      .force('collide', forceCollide<SimNode>((d) => d.radius + (compact ? 6 : 2.2)).iterations(1))
      .alphaDecay(nodes.length > 800 ? 0.038 : 0.028);

    // Pre-warm layout synchronously so graph opens cleanly unfurled
    const warmupTicks = nodes.length > 1000 ? 45 : 70;
    sim.stop();
    for (let i = 0; i < warmupTicks; i++) {
      sim.tick();
    }

    // Fit camera when this is a fresh layout OR when the visible graph scope changed drastically (e.g. Global <-> Local 2-Hop)
    const prevCount = prevPos.size;
    const countShiftedDrastically =
      prevCount > 0 &&
      Math.abs(simNodes.length - prevCount) / Math.max(simNodes.length, prevCount) > 0.35;
    if ((prevCount === 0 || countShiftedDrastically || compact) && simNodes.length > 0) {
      fitGraphToViewport();
    }

    sim.on('tick', () => {
      scheduleDraw();
    });
    sim.alpha(0.32).restart();
    simRef.current = sim;
    scheduleDraw();

    return () => {
      sim.stop();
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, [nodes, edges, subjectGroups, repelStrength, linkDistance, compact]);

  // Fast re-color without restarting physics
  useEffect(() => {
    const groupColorMap = new Map(subjectGroups.map((g) => [g.slug, g.color_hex]));
    for (const sn of simNodesRef.current) {
      sn.color = getNodeColor(sn.data, colorMode, groupColorMap);
    }
    scheduleDraw();
  }, [colorMode, subjectGroups]);

  // Redraw when highlight/selection changes
  useEffect(() => {
    scheduleDraw();
  }, [selectedNodeId, highlightedPathIds, highlightedEdgeKeys, showArrows]);

  // Fly camera to focusNodeId when explicitly requested (focusSeq enables re-flying to same node)
  useEffect(() => {
    if (!focusNodeId) return;
    const target = simNodesRef.current.find((n) => n.id === focusNodeId);
    if (!target || target.x === undefined || target.y === undefined) return;
    const nextK = Math.max(transformRef.current.k, compact ? 1.15 : 1.55);
    transformRef.current = {
      x: -target.x * nextK,
      y: -target.y * nextK,
      k: nextK,
    };
    scheduleDraw();
  }, [focusNodeId, focusSeq, compact]);

  // Resize observer for crisp HiDPI rendering
  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;

    const resize = () => {
      const rect = container.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const w = Math.max(240, Math.floor(rect.width));
      const h = Math.max(200, Math.floor(height ?? rect.height));
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      scheduleDraw();
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(container);
    return () => ro.disconnect();
  }, [height]);

  // Screen <-> graph world coordinate transforms
  const screenToWorld = (clientX: number, clientY: number) => {
    const canvas = canvasRef.current;
    if (!canvas) return { wx: 0, wy: 0, sx: 0, sy: 0 };
    const rect = canvas.getBoundingClientRect();
    const sx = clientX - rect.left;
    const sy = clientY - rect.top;
    const { x: tx, y: ty, k } = transformRef.current;
    const wx = (sx - rect.width / 2 - tx) / k;
    const wy = (sy - rect.height / 2 - ty) / k;
    return { wx, wy, sx, sy };
  };

  const hitTestNode = (wx: number, wy: number): SimNode | null => {
    const k = transformRef.current.k;
    const pad = 5 / Math.sqrt(k);
    const list = simNodesRef.current;
    for (let i = list.length - 1; i >= 0; i--) {
      const n = list[i];
      if (n.x === undefined || n.y === undefined) continue;
      const r = n.radius + pad;
      const dx = wx - n.x;
      const dy = wy - n.y;
      if (dx * dx + dy * dy <= r * r) {
        return n;
      }
    }
    return null;
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { wx, wy } = screenToWorld(e.clientX, e.clientY);
    const hit = hitTestNode(wx, wy);
    pointerMovedRef.current = false;
    e.currentTarget.setPointerCapture(e.pointerId);

    if (hit) {
      draggingNodeRef.current = hit;
      hit.fx = hit.x;
      hit.fy = hit.y;
      simRef.current?.alphaTarget(0.25).restart();
    } else {
      panningRef.current = {
        startX: e.clientX,
        startY: e.clientY,
        origX: transformRef.current.x,
        origY: transformRef.current.y,
      };
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const { wx, wy, sx, sy } = screenToWorld(e.clientX, e.clientY);

    if (draggingNodeRef.current) {
      pointerMovedRef.current = true;
      draggingNodeRef.current.fx = wx;
      draggingNodeRef.current.fy = wy;
      scheduleDraw();
      return;
    }

    if (panningRef.current) {
      const dx = e.clientX - panningRef.current.startX;
      const dy = e.clientY - panningRef.current.startY;
      if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
        pointerMovedRef.current = true;
      }
      transformRef.current = {
        ...transformRef.current,
        x: panningRef.current.origX + dx,
        y: panningRef.current.origY + dy,
      };
      scheduleDraw();
      return;
    }

    const hit = hitTestNode(wx, wy);
    if (hit?.id !== hoveredRef.current?.id) {
      hoveredRef.current = hit;
      scheduleDraw();
    }
    if (hit) {
      setTooltip({ node: hit.data, x: sx, y: sy });
    } else {
      setTooltip(null);
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }

    if (draggingNodeRef.current) {
      const dropped = draggingNodeRef.current;
      dropped.fx = null;
      dropped.fy = null;
      draggingNodeRef.current = null;
      simRef.current?.alphaTarget(0);
      if (!pointerMovedRef.current) {
        propsRef.current.onSelectNode(dropped.data);
      }
      return;
    }

    if (panningRef.current) {
      panningRef.current = null;
      if (!pointerMovedRef.current) {
        propsRef.current.onSelectNode(null);
      }
    }
  };

  const handlePointerCancel = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    if (draggingNodeRef.current) {
      draggingNodeRef.current.fx = null;
      draggingNodeRef.current.fy = null;
      draggingNodeRef.current = null;
      simRef.current?.alphaTarget(0);
    }
    panningRef.current = null;
  };

  const handleDoubleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const { wx, wy } = screenToWorld(e.clientX, e.clientY);
    const hit = hitTestNode(wx, wy);
    if (hit) {
      propsRef.current.onDoubleClickNode?.(hit.data);
    }
  };

  // Non-passive wheel listener so zoom-to-cursor prevents page scroll cleanly without Chrome passive-listener warnings
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const sx = e.clientX - rect.left - rect.width / 2;
      const sy = e.clientY - rect.top - rect.height / 2;
      const { x, y, k } = transformRef.current;
      const factor = e.deltaY < 0 ? 1.16 : 1 / 1.16;
      const nextK = Math.max(0.14, Math.min(6, k * factor));
      const ratio = nextK / k;
      transformRef.current = {
        x: sx - (sx - x) * ratio,
        y: sy - (sy - y) * ratio,
        k: nextK,
      };
      scheduleDraw();
    };
    canvas.addEventListener('wheel', onWheel, { passive: false });
    return () => canvas.removeEventListener('wheel', onWheel);
  }, []);

  const zoomBy = (factor: number) => {
    const { x, y, k } = transformRef.current;
    const nextK = Math.max(0.14, Math.min(6, k * factor));
    const ratio = nextK / k;
    transformRef.current = { x: x * ratio, y: y * ratio, k: nextK };
    scheduleDraw();
  };

  const resetView = () => {
    fitGraphToViewport();
  };

  return (
    <div
      ref={containerRef}
      className={`wiki-graph-canvas-wrap${compact ? ' compact' : ''}`}
      style={height ? { height } : undefined}
    >
      <canvas
        ref={canvasRef}
        className="wiki-graph-canvas"
        aria-label="Interactive Palladium Fantasy wiki network graph"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerCancel}
        onPointerLeave={() => {
          hoveredRef.current = null;
          setTooltip(null);
          scheduleDraw();
        }}
        onDoubleClick={handleDoubleClick}
      />

      <div className="wiki-graph-zoom-controls" aria-label="Graph zoom controls">
        <button type="button" className="btn btn-sm" onClick={() => zoomBy(1.3)} title="Zoom in">
          +
        </button>
        <button type="button" className="btn btn-sm" onClick={() => zoomBy(1 / 1.3)} title="Zoom out">
          −
        </button>
        <button type="button" className="btn btn-sm" onClick={resetView} title="Reset view">
          Fit
        </button>
      </div>

      {tooltip && (
        <div
          className="wiki-graph-tooltip"
          style={{
            left: Math.max(
              8,
              Math.min(tooltip.x + 14, (containerRef.current?.clientWidth ?? 400) - 248),
            ),
            top: Math.max(
              8,
              Math.min(tooltip.y - 12, (containerRef.current?.clientHeight ?? 320) - 108),
            ),
          }}
        >
          <div className="wiki-graph-tooltip-title">{tooltip.node.name}</div>
          <div className="wiki-graph-tooltip-meta mono">
            {tooltip.node.entity_type} · {tooltip.node.book_code} · {tooltip.node.edition} ·{' '}
            {tooltip.node.degree} links
          </div>
          {tooltip.node.subcluster && (
            <div className="wiki-graph-tooltip-sub">{tooltip.node.subcluster}</div>
          )}
          {tooltip.node.inconsistency_count > 0 && (
            <div className="wiki-graph-tooltip-warn">
              {tooltip.node.inconsistency_count} lore inconsistency flag
              {tooltip.node.inconsistency_count === 1 ? '' : 's'}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
