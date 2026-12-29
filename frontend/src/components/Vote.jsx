import { useEffect, useRef, useState } from "react";
import ClubApi from "../lib/api.service";

const VOTE_SYNC_EVENT = "club:vote";

export default function Vote({
    resource = "post",
    initialUpvotes = 0,
    initialIsVoted = false,
    initialUpvoteTimestamp,
    hoursToRetractVote = 0,
    isDisabled = false,
    isInline = false,
    isSmall = false,
    voteUrl,
    variant = "upvote",
    caption = "",
}) {
    const [count, setCount] = useState(initialUpvotes);
    const [voted, setVoted] = useState(initialIsVoted || Boolean(initialUpvoteTimestamp));
    const [timestamp, setTimestamp] = useState(Number(initialUpvoteTimestamp));
    const busy = useRef(false);
    const [error, setError] = useState("");

    useEffect(() => {
        if (!voteUrl) return;
        const onSync = (event) => {
            if (event.detail?.voteUrl !== voteUrl) return;
            setCount(event.detail.count);
            setVoted(event.detail.voted);
            setTimestamp(event.detail.timestamp);
            setError("");
        };
        window.addEventListener(VOTE_SYNC_EVENT, onSync);
        return () => window.removeEventListener(VOTE_SYNC_EVENT, onSync);
    }, [voteUrl]);

    async function toggle(event) {
        event.preventDefault();
        if (
            isDisabled ||
            busy.current ||
            (voted && timestamp && (Date.now() - timestamp) / 3600000 > hoursToRetractVote)
        )
            return;
        busy.current = true;
        try {
            const data = await ClubApi[voted ? "delete" : "post"](voteUrl);
            const nextCount = Number(data[resource].upvotes);
            setCount(nextCount);
            setVoted(data.is_voted);
            setTimestamp(data.upvoted_timestamp);
            setError("");
            if (voteUrl) {
                window.dispatchEvent(new CustomEvent(VOTE_SYNC_EVENT, {
                    detail: { voteUrl, count: nextCount, voted: data.is_voted, timestamp: data.upvoted_timestamp },
                }));
            }
        } catch (failure) {
            setError(failure.message);
        } finally {
            busy.current = false;
        }
    }
    return (
        <a
            href={voteUrl}
            title={error || undefined}
            onClick={toggle}
            className={`upvote ${voted && !isDisabled ? "upvote-voted" : ""} ${isDisabled ? "upvote-disabled" : ""} ${
                isInline ? "upvote-type-inline" : ""
            } ${isSmall ? "upvote-type-small" : ""} ${variant === "checkbox" ? "upvote-type-checkbox" : ""}`}
        >
            {variant === "checkbox" ? (
                <>
                    <span className="upvote-checkbox-icon">
                        <i className={voted || isDisabled ? "fas fa-check-square" : "far fa-square"} />
                    </span>
                    {caption && !isDisabled && <span className="upvote-checkbox-caption">{caption}</span>}
                </>
            ) : (
                count
            )}
        </a>
    );
}
