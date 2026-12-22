"""Shared SQL for team inventory. Personal ownership and pack receipts are unchanged."""


def team_eligible(event_id, card="c", *, collector=False):
    """Use alongside active_packs p and held_cards c (or h).

    event_id is a SQL parameter expression, or None for the global fixture roster.
    Only the most recent transfer matters. First assignments have no cutoff.
    """
    moves = "event_moves" if event_id else "team_moves"
    scope = f"mv.eventId={event_id} AND mv.fromTeam IS NOT NULL AND" if event_id else ""
    holder = f"{card}.owner_id" if collector else f"{card}.holder"
    # Recent pulls describe the original collector. A later swap must not
    # relabel that original pull as a contribution to their new team.
    acquired = f"""({card}.owner_id={holder}
        AND CASE WHEN mv.lastPack IS NULL THEN julianday(p.earnedAt)>julianday(mv.created)
                 ELSE p.sequence>mv.lastPack AND julianday(p.earnedAt)>=julianday(mv.created) END)"""
    if not collector:
        for column, recipient in (("x", "b"), ("y", "a")):
            acquired += f""" OR EXISTS (
                SELECT 1 FROM live_swaps s WHERE s.{column}={card}.copy_id AND s.{recipient}={holder}
                  AND (s.id>mv.lastSwap OR (mv.lastSwap IS NULL AND julianday(s.created)>julianday(mv.created))))"""
    return f"""coalesce((SELECT ({acquired}) FROM {moves} mv
        WHERE {scope} mv.playerId={holder} ORDER BY mv.id DESC LIMIT 1), 1)"""
