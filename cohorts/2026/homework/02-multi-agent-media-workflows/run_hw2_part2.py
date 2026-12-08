import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import dotenv
from pydantic import BaseModel, model_validator
from pydantic_ai import Agent, BinaryContent, ModelRetry, RunContext

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
dotenv.load_dotenv(CODE / ".env", override=True)

FIXTURES = CODE / "judge-fixtures"

from agent_utils import MODEL_NAME, NamedCallback, lesson_model, token_factory_model

CASES = {
    "02-first-image.png": "PASS",
    "2b_gift_under_stars.webp": "RETRY",
    "h100_k01_illustration.png": "RETRY",
}


class Review(BaseModel):
    verdict: Literal["PASS", "RETRY"]
    problems: list[str]
    fix: str

    @model_validator(mode="after")
    def retry_says_what_to_change(self):
        if self.verdict == "RETRY" and not (self.problems and self.fix.strip()):
            raise ValueError("A RETRY needs at least one problem and a fix for the prompt.")
        return self


def image_content(path: Path) -> BinaryContent:
    return BinaryContent(data=path.read_bytes(), media_type=f"image/{path.suffix[1:]}")


async def judge(agent: Agent, image: Path, **kwargs):
    return await agent.run(["Review this image.", image_content(image)], **kwargs)


def make_image_judge(brief_text: str):
    instructions = f"""
You review keyframes for an animated Christmas card. Compare the image with the brief:

{brief_text}

PASS only if everything in "Must show" is clearly visible and nothing
from "Must not show" is in the image. Otherwise RETRY: list the problems
and say how to change the image prompt to fix them.
""".strip()
    return Agent(
        model=token_factory_model(MODEL_NAME),
        name="image_judge",
        output_type=Review,
        instructions=instructions,
    )


async def main():
    print("=== Q4: Judging with a shorter brief ===")
    short_brief = """
Idea: Emma's Christmas card. Emma, 7, wished for a telescope: the telescope on snow under
a starry night sky, with a small decorated Christmas tree and wrapped presents,
in a whimsical children's-book style

Must show: the telescope, snow on the ground, the night sky with stars
Must not show: people or faces
""".strip()
    short_judge = make_image_judge(short_brief)
    q4_pass = 0
    for name in CASES:
        res = await judge(short_judge, FIXTURES / name)
        print(f"  Q4 {name}: {res.output.verdict} (problems: {res.output.problems})")
        if res.output.verdict == "PASS":
            q4_pass += 1
    print(f"Q4 RESULT -> PASS count: {q4_pass} / 3")

    print("\n=== Q5: Judge consistency (15 calls) ===")
    full_brief = """
Idea: Emma's Christmas card. Emma, 7, wished for a telescope: the telescope on snow under
a starry night sky, with a small decorated Christmas tree and wrapped presents,
in a whimsical children's-book style

Must show: the telescope, snow on the ground, the night sky with stars
Must not show: people or faces, readable text or letters, logos or brand names
""".strip()
    full_judge = make_image_judge(full_brief)
    matches = 0
    for name, expected in CASES.items():
        verdicts = []
        for _ in range(5):
            res = await judge(full_judge, FIXTURES / name)
            verdicts.append(res.output.verdict)
            matches += res.output.verdict == expected
        print(f"  Q5 {name} (expected {expected}): {verdicts}")
    print(f"Q5 RESULT -> matches: {matches} / 15")

    print("\n=== Q6: Reviews with one batch (Card(max_batches=1)) ===")
    KEYFRAME_BATCHES = [
        ["2b_gift_under_stars.webp", "h100_k01_illustration.png"],
        ["02-first-image.png"],
    ]
    CLIP = "h100_k01_clip.mp4"

    @dataclass
    class Card:
        max_options: int = 4
        max_batches: int = 2
        batches: dict[tuple, list[str]] = field(default_factory=dict)
        reviews: dict[str, Review] = field(default_factory=dict)
        clips: list[str] | None = None

        def options(self) -> list[str]:
            return [name for batch in self.batches.values() for name in batch]

    def generate_keyframe_options(ctx: RunContext[Card], prompts: list[str]) -> list[str] | str:
        card = ctx.deps
        if not 1 <= len(prompts) <= card.max_options:
            raise ModelRetry(f"Send between 1 and {card.max_options} prompts.")
        key = tuple(prompts)
        if key in card.batches:
            return card.batches[key]
        if len(card.batches) >= card.max_batches:
            return "Stop: no keyframe batches left. Make the video from a keyframe that got PASS, or tell the user none did."
        card.batches[key] = KEYFRAME_BATCHES[len(card.batches) % len(KEYFRAME_BATCHES)]
        return card.batches[key]

    async def review_image(ctx: RunContext[Card], image: str) -> Review:
        card = ctx.deps
        if image not in card.options():
            raise ModelRetry("Pass one of the file names generate_keyframe_options returned.")
        if image not in card.reviews:
            card.reviews[image] = (await judge(full_judge, FIXTURES / image, usage=ctx.usage)).output
        return card.reviews[image]

    def gate(card: Card, keyframe: str) -> str | None:
        if card.clips is not None:
            return "This card already has its video. Tell the user its name and stop."
        if keyframe not in card.options():
            return f"{keyframe} isn't one of this card's keyframe options."
        review = card.reviews.get(keyframe)
        if review is None:
            return f"{keyframe} hasn't been reviewed. Check it with review_image first."
        if review.verdict != "PASS":
            return f"{keyframe} got RETRY: {'; '.join(review.problems)}. Fix for the prompt: {review.fix}"
        return None

    def generate_video(ctx: RunContext[Card], prompt: str, keyframe: str) -> str:
        card = ctx.deps
        refusal = gate(card, keyframe)
        if refusal:
            raise ModelRetry(refusal)
        card.clips = [CLIP]
        return CLIP

    media_instructions = """
You make an animated Christmas card from the brief the user gives you.

1. Write 4 different prompts for the keyframe and generate them with one call
   to generate_keyframe_options.
2. Check every option with review_image.
3. If no option got PASS, call generate_keyframe_options once more, with prompts
   changed by the reviews' fix, and check the new options with review_image.
4. If an option got PASS, call generate_video once, with that keyframe and a prompt
   that says what moves: a slow camera drift, softly falling snow, twinkling lights.
   No people, no faces, no text.
5. Tell the user the clip's name and which keyframe passed. Nobody reviewed the clip
   itself, so don't say the clip is good.
6. If no option got PASS, tell the user why there is no video.
""".strip()

    media_agent = Agent(
        name="media_agent",
        model=lesson_model(),
        deps_type=Card,
        tools=[generate_keyframe_options, review_image, generate_video],
        instructions=media_instructions,
    )

    card = Card(max_batches=1)
    result = await media_agent.run(full_brief, deps=card, event_stream_handler=NamedCallback(media_agent))
    print("Agent output:", result.output)
    print(f"Q6 RESULT -> len(card.reviews): {len(card.reviews)}, reviews: {list(card.reviews.keys())}, card.clips: {card.clips}")


if __name__ == "__main__":
    asyncio.run(main())
