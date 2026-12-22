package com.jobsanthai.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

public class ExtractedProfileDto {
    private String role;
    private String city;
    private String skills;
    private String experience;
    private String shift;

    @JsonProperty("expected_salary")
    private Integer expectedSalary;

    public String getRole() { return role; }
    public void setRole(String role) { this.role = role; }

    public String getCity() { return city; }
    public void setCity(String city) { this.city = city; }

    public String getSkills() { return skills; }
    public void setSkills(String skills) { this.skills = skills; }

    public String getExperience() { return experience; }
    public void setExperience(String experience) { this.experience = experience; }

    public String getShift() { return shift; }
    public void setShift(String shift) { this.shift = shift; }

    public Integer getExpectedSalary() { return expectedSalary; }
    public void setExpectedSalary(Integer expectedSalary) { this.expectedSalary = expectedSalary; }
}
