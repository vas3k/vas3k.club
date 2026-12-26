# Posts and publication

## Record and audience

`Post` stores the author, type, slug, optional room, source text, cached HTML and type-specific metadata. `visibility` controls draft, link-only or general distribution. `is_public` controls access outside the Club. `is_room_only` affects feed inclusion. `moderation_status` records review. Check these separately. [Post model](../../posts/models/post.py)

The detail view resolves the slug and redirects an outdated type URL. Authors, coauthors and moderators can edit. Curators can also view drafts. After checking draft access, apply member permissions to non-public posts.

## Choose a format

- Use articles and guides for firsthand experience, decisions and results. Project posts validate a description. Link posts capture a URL preview and should explain why the material merits discussion.
- A good question explains the situation, criteria and attempts so multiple readers can learn from the answers. Quick personal questions fit Справочная or a topical chat. [Posting guide](https://vas3k.club/post/10447/)
- Threads can prefill comments. Battles store sides and use a specialized comment form. Events preserve participants across metadata edits and sort by event time in the calendar. Requests can display voters. Weekly digests render stored HTML. Intro publication follows account review.

## Compose and publish

`create_or_edit` selects a form through [POST_TYPE_MAP](../../posts/forms/compose.py) and rejects types without a compose form. Docs use the text form without coauthors. Check the type’s compose template, renderer and show template together. Assign the current user only when the post lacks an author. Exclude the actual author from initial coauthors, picker suggestions and submitted slugs. Preserve other coauthors.

Keep requests members-only on creation and edit. Preserve coauthors, room, feed suppression and collectible tag when the picker inputs are missing. Create collectible tags only after form validation and post checks pass. An explicit empty selection clears the corresponding field subject to moderation restrictions. Lock public access changes for non-moderators once a published members-only post reaches the comment threshold for removal. Preserve feed suppression on posts without a room. Update battle sides without replacing unrelated metadata.

Check link form fields before fetching remote metadata. Saving clears cached HTML. Creation or saving a draft subscribes the editor to all comments. An explicit publish starts fresh [moderation](moderation.md), updates publication and activity timestamps and queues review, follower and online-channel jobs. For non-drafts refresh room activity, search and linked posts. Label, coauthor and published intro changes have their own notifications.

## Removal

- **Unpublish** returns the post to drafts and clears publication time. The web view checks `is_safely_deletable_by_author` for the author. Moderators bypass that comment-count check.
- **Delete and restore** are author-only web actions. Soft deletion records deletion time and hides the post as a draft. Restoring clears the deletion marker and leaves a draft.
- **Clear** lets the author or a moderator replace the body and anonymize the author while preserving the title and discussion.
