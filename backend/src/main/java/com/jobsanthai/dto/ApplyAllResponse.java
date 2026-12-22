package com.jobsanthai.dto;

import java.util.List;

public class ApplyAllResponse {
    private int appliedCount;
    private int skippedCount;
    private List<Long> appliedJobIds;
    private List<Long> skippedJobIds;
    private String message;

    public ApplyAllResponse(
            int appliedCount,
            int skippedCount,
            List<Long> appliedJobIds,
            List<Long> skippedJobIds,
            String message) {
        this.appliedCount = appliedCount;
        this.skippedCount = skippedCount;
        this.appliedJobIds = appliedJobIds;
        this.skippedJobIds = skippedJobIds;
        this.message = message;
    }

    public int getAppliedCount() { return appliedCount; }
    public int getSkippedCount() { return skippedCount; }
    public List<Long> getAppliedJobIds() { return appliedJobIds; }
    public List<Long> getSkippedJobIds() { return skippedJobIds; }
    public String getMessage() { return message; }
}
