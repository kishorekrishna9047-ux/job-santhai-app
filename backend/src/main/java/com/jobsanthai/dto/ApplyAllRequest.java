package com.jobsanthai.dto;

import java.util.List;

public class ApplyAllRequest {
    private List<Long> jobIds;
    private String language = "en";

    public List<Long> getJobIds() { return jobIds; }
    public void setJobIds(List<Long> jobIds) { this.jobIds = jobIds; }

    public String getLanguage() { return language; }
    public void setLanguage(String language) { this.language = language; }
}
