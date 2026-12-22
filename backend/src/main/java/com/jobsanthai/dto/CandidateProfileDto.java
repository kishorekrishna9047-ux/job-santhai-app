package com.jobsanthai.dto;

public class CandidateProfileDto {
    private String role;
    private String city;
    private String skills;
    private String experience;
    private String shift;
    private Integer expectedSalary;

    public CandidateProfileDto() {}

    public CandidateProfileDto(String role, String city, String skills, String experience, String shift, Integer expectedSalary) {
        this.role = role;
        this.city = city;
        this.skills = skills;
        this.experience = experience;
        this.shift = shift;
        this.expectedSalary = expectedSalary;
    }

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
