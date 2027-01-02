"""ASU AIR replication of the stateless five-second individual pilot."""

import argparse
import json
import signal
import urllib.request
from fcntl import LOCK_EX, LOCK_NB, flock

import campaign
import capacity
from analyze import diagnostics, usage
from audit import replay
from clearance_check import compare


def verify():
    records = campaign.ledger()
    for path in sorted(campaign.OUT.glob("*/metrics.json")):
        folder = path.parent
        replay(folder)
        metrics = campaign.reevaluate(folder)
        if metrics != json.loads(path.read_text()):
            raise campaign.Stop(f"Score mismatch for {folder.name}")
        rows = [json.loads(line) for line in (folder / "trace.jsonl").read_text().splitlines()]
        calls = [r for r in records if r["cell"] == folder.name]
        print(json.dumps(dict(metrics=metrics, usage=usage(calls), diagnostics=diagnostics(rows, metrics))))
        if folder.name != "calibration":
            print("Clearances only", compare(folder))
            first = next(
                (r["time"] for r in rows if any(c["action"]["type"] == "go_around" for c in r["executed_commands"])),
                None,
            )
            if first is not None:
                print(f"No commands from first go-around at {first} s", compare(folder, stop_at=first))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["qwen35-27b", "qwen35-397b-a17b", "qwen35-122b-a10b", "deepseek-v4-1-flash"])
    loads = {f"load{n}": n for n in capacity.LOADS if n > 2}
    variants = {f"load{n}_{g}": g for g in capacity.GEOMETRIES for n in (5, 6)}
    loads.update({case: loads[case.split("_")[0]] for case in variants})
    parser.add_argument("case", choices=["calibration", "dev", *campaign.heldout(), *loads, "verify"])
    args = parser.parse_args()
    deepseek = args.model.startswith("deepseek")
    campaign.OUT = campaign.ROOT.parent / "outputs" / ("air-deepseek-v1" if deepseek else "air-fp8-v1") / args.model
    study = campaign.OUT
    if args.case == "verify":
        if not list(campaign.OUT.glob("*/metrics.json")):
            raise campaign.Stop("No completed runs")
        verify()
        for folder in sorted([*study.glob("transfer/*"), *study.glob("capacity/*")]):
            campaign.OUT = folder
            verify()
        return
    if args.case in campaign.heldout():
        # Keep independent episodes in separate request journals and process locks.
        campaign.OUT = study / "transfer" / args.case
    if args.case in loads:
        campaign.OUT = study / "capacity" / args.case

    from dotenv import dotenv_values

    env = dotenv_values(campaign.ROOT.parents[1] / ".env")
    endpoint = env["OPENAI_BASE_URL"].rstrip("/")
    if endpoint != "https://openai.rc.asu.edu/v1":
        raise SystemExit("Expected ASU AIR v1 endpoint")
    options = campaign.MODEL["options"]
    settings = dict(
        model=args.model,
        temperature=options["temperature"],
        seed=options["seed"],
        max_tokens=options["num_predict"],
        response_format={"type": "json_object"},
        chat_template_kwargs={"enable_thinking": False},
        stream=False,
    )

    if deepseek:
        settings.pop("chat_template_kwargs")
        settings["reasoning_effort"] = "none"

    def generate(route, payload):
        body = dict(settings, messages=[dict(role="user", content=payload["prompt"])])
        req = urllib.request.Request(
            endpoint + "/chat/completions",
            campaign.encode(body).encode(),
            {"Content-Type": "application/json", "Authorization": "Bearer " + env["OPENAI_API_KEY"]},
        )
        with urllib.request.urlopen(req, timeout=campaign.TIMEOUT) as response:
            data = json.load(response)
        choice = data["choices"][0]
        usage = data["usage"]
        if data["model"] != campaign.MODEL["model"]:
            raise campaign.Stop(f"Unexpected deployment {data['model']}")
        return dict(
            model=data["model"],
            done=True,
            done_reason=choice["finish_reason"],
            prompt_eval_count=usage["prompt_tokens"],
            eval_count=usage["completion_tokens"],
            response=choice["message"]["content"] or "",
        )

    campaign.MODEL = dict(settings, endpoint=endpoint, options=options, requested_model=args.model)
    campaign.MODEL["model"] = args.model + ("" if deepseek else "-fp8")
    campaign.request = generate
    signal.signal(signal.SIGALRM, campaign.timeout)
    (campaign.OUT / "requests").mkdir(parents=True, exist_ok=True)
    with (campaign.OUT / "lock").open("a") as lock:
        flock(lock, LOCK_EX | LOCK_NB)
        if args.case == "calibration":
            campaign.run(mode="calibration")
        elif args.case in loads:

            def passed(folder):
                path = folder / "manifest.json"
                if not (folder / "metrics.json").exists():
                    return False
                manifest = json.loads(path.read_text())
                return manifest["agent_config"] == campaign.MODEL and campaign.reevaluate(folder)["mission_success"]

            if (
                not passed(study / "dev-5-0")
                or sum(passed(study / "transfer" / case / f"{case}-5-0") for case in campaign.heldout()) < 2
            ):
                raise campaign.Stop("Capacity gate not met")
            doc = capacity.stream(loads[args.case], variants.get(args.case))
            print("Feasibility", capacity.validate(doc), flush=True)
            campaign.run(args.case, scenario_doc=doc)
        elif (study / "calibration/metrics.json").exists():
            campaign.run(args.case)
        else:
            raise SystemExit("Run calibration first")


if __name__ == "__main__":
    try:
        main()
    except campaign.Stop as error:
        raise SystemExit(str(error)) from None
