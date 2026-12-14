"""Screen global step caps against both frozen 8,192-step reference histories."""
# Smallest timestep_limit in the 16,384 STAGE records of each reference.
# review.py verifies both bounds using the original trace digests.
MIN_LIMIT = {"fixed": 0.0011489492976153614, "rigid-rest": 0.0012187657536325224}


def eligible(cases):
    return {key: job for key, job in cases.items()
            if job["mode"] != "global" or job["end"] / job["count"] <= MIN_LIMIT[job["frame"]]}
