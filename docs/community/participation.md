# Votes, subscriptions and rewards

## Reader actions

- `PostVote` and `CommentVote` record a member’s vote on a target. Creation uses `get_or_create`. Update target and author counters only for a new vote or successful retraction. Post counter methods also update coauthors by slug. Respect the retraction window. Authors cannot vote on their own work and coauthors cannot vote on their post, subject to the god-role exception.
- Clickers record their own per-user interaction. Bookmarks save a post for later. The bookmarks page uses the viewer’s post queryset and orders by bookmark time.
- `PostSubscription` selects all comments or top-level comments for a single post. Unsubscribing deletes that record. A [room subscription](rooms-and-network.md) controls different notifications and also stores Telegram presence. Following a member has separate post and comment preferences.

## Recognition

A `Badge` defines its price in membership days. `UserBadge` records the giver, recipient and target. Reject self-awards and insufficient remaining time. Create the award, reduce the giver’s membership expiry and update cached badge counts on the post or comment in one transaction. Preserve unrelated metadata. [Award operation](../../badges/models.py)

Achievements use their own grants and `update_achievements` catalog sync. Profile tags help members find common interests. `toggle_tag` updates ownership and search tags. `update_tags` can prune removed entries in managed groups. Collectible tags on posts and editorial labels have separate effects.

## Events and tickets

An event RSVP changes the participant list in post metadata. Preserve it when updating event details. The calendar orders entries by event time.

Paid tickets use a separate [Stripe handler](../../tickets/views.py). Match products to `Ticket` records and record one `TicketSale` per purchased unit. The buyer can lack a Club account. Recalculate `tickets_sold` from sales and check the payment link against capacity. A linked member may also earn an achievement. Account for multiple units and webhook redelivery before changing fulfillment. An RSVP alone grants no paid ticket.
